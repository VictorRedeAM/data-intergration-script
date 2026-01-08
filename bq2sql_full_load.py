import pandas as pd
from google.cloud import bigquery
import pyodbc
import logging
from datetime import datetime
import sys
import os
import hashlib
import json

# Importar configurações do arquivo config.py
import config

# ============================
# 1. CONFIGURAÇÃO DE LOGS
# ============================
def setup_logging():
    log_dir = config.LOG_DIR if hasattr(config, 'LOG_DIR') else "logs"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    log_filename = f"{log_dir}/bq2sql_full_load_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    
    log_level = getattr(config, 'LOG_LEVEL', 'INFO')
    logging.basicConfig(
        level=getattr(logging, log_level),
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_filename, encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger(__name__)

# ============================
# 2. CONFIGURAÇÕES (Importadas do config.py)
# ============================
# Obter configurações ativas do SQL Server
SQL_CONFIG = config.get_sql_config()

# BigQuery
GCP_KEY_PATH = config.GCP_KEY_PATH
PROJECT_ID = config.PROJECT_ID
DATASET = config.DATASET
TABELA = config.TABELA

# SQL Server (usando configurações ativas)
SQL_SERVER = SQL_CONFIG['server']
SQL_PORT = SQL_CONFIG['port']
SQL_DATABASE = SQL_CONFIG['database']
SQL_USER = SQL_CONFIG['user']
SQL_PASSWORD = SQL_CONFIG['password']
SQL_SCHEMA = SQL_CONFIG['schema']
SQL_TABELA_DESTINO = SQL_CONFIG['tabela_destino']
SQL_TABELA_CONTROLE = SQL_CONFIG['tabela_controle']

BATCH_SIZE = config.BATCH_SIZE

# ============================
# 3. FUNÇÕES AUXILIARES
# ============================
def get_sql_connection():
    """
    Cria conexão com SQL Server usando configurações do config.py
    Suporta porta customizada e múltiplos ambientes
    """
    logger = logging.getLogger(__name__)
    
    # Construir string de conexão
    if SQL_PORT:
        server_string = f"{SQL_SERVER},{SQL_PORT}"
    else:
        server_string = SQL_SERVER
    
    # String de conexão com suporte a TrustServerCertificate
    connection_string = (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={server_string};"
        f"DATABASE={SQL_DATABASE};"
        f"UID={SQL_USER};"
        f"PWD={SQL_PASSWORD};"
        f"Connection Timeout=120;"
        f"TrustServerCertificate=yes"
    )
    
    try:
        logger.info(f"Conectando ao SQL Server: {server_string}")
        logger.info(f"Database: {SQL_DATABASE}")
        conn = pyodbc.connect(connection_string)
        logger.info("Conexão estabelecida com sucesso!")
        return conn
    except pyodbc.Error as e:
        logger.error(f"Erro ao conectar ao SQL Server {server_string}: {str(e)}")
        raise Exception(f"Erro ao conectar ao SQL Server {server_string}: {str(e)}")

def create_control_table(cursor):
    """Cria a tabela de controle de metadados se não existir"""
    create_table_sql = f"""
    IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='metadata_controle_importacao' AND xtype='U')
    CREATE TABLE {SQL_TABELA_CONTROLE} (
        id INT IDENTITY(1,1) PRIMARY KEY,
        tabela_origem NVARCHAR(255) NOT NULL,
        ultima_execucao DATETIME2 NOT NULL,
        numero_linhas_importadas INT NOT NULL,
        hash_dados NVARCHAR(255),
        status_execucao NVARCHAR(50) NOT NULL,
        data_criacao DATETIME2 DEFAULT GETDATE(),
        data_atualizacao DATETIME2 DEFAULT GETDATE()
    )
    """
    cursor.execute(create_table_sql)
    cursor.commit()

def get_last_execution(cursor, tabela_origem):
    """Obtém informações da última execução para uma tabela"""
    query = f"""
    SELECT TOP 1 ultima_execucao, numero_linhas_importadas, hash_dados, status_execucao
    FROM {SQL_TABELA_CONTROLE}
    WHERE tabela_origem = ? AND status_execucao = 'SUCESSO'
    ORDER BY ultima_execucao DESC
    """
    cursor.execute(query, (tabela_origem,))
    result = cursor.fetchone()
    
    if result:
        return {
            'ultima_execucao': result[0],
            'numero_linhas_importadas': result[1],
            'hash_dados': result[2],
            'status_execucao': result[3]
        }
    return None

def generate_data_hash(df):
    """Gera hash dos dados para verificação de integridade"""
    # Converte DataFrame para string e gera hash MD5
    data_string = df.to_string(index=False)
    return hashlib.md5(data_string.encode('utf-8')).hexdigest()

def extract_data_from_bigquery():
    """Extrai dados da tabela do BigQuery, opcionalmente filtrados por competência"""
    logger = logging.getLogger(__name__)
    
    try:
        logger.info("Conectando ao BigQuery...")
        client = bigquery.Client.from_service_account_json(GCP_KEY_PATH)
        
        # Determinar competência a consultar
        competencia_filtro = None
        
        # Verificar se há filtro automático (primeiro dia do mês atual)
        if hasattr(config, 'COMPETENCIA_AUTO') and config.COMPETENCIA_AUTO:
            from datetime import datetime
            hoje = datetime.now()
            competencia_filtro = hoje.strftime('%Y%m01')  # Primeiro dia do mês atual
            logger.info(f"Usando competência automática (mês atual): {competencia_filtro}")
        
        # Verificar se há filtro manual configurado
        elif hasattr(config, 'COMPETENCIA_FILTRO') and config.COMPETENCIA_FILTRO:
            competencia_filtro = str(config.COMPETENCIA_FILTRO).strip()
            logger.info(f"Usando competência configurada: {competencia_filtro}")
        
        # Construir query com ou sem filtro
        if competencia_filtro:
            # Query filtrada por competência - GARANTE que busca APENAS o mês especificado
            # Tenta múltiplos formatos: DATE, STRING YYYYMMDD, STRING YYYY-MM-DD
            # Extrai ano, mês e dia da competência
            ano = competencia_filtro[:4]
            mes = competencia_filtro[4:6]
            dia = competencia_filtro[6:8]
            data_formatada = f"{ano}-{mes}-{dia}"  # Formato DATE: 2025-10-01
            
            query = f"""
            SELECT *
            FROM `{PROJECT_ID}.{DATASET}.{TABELA}`
            WHERE (
                -- Tentar como DATE
                COMPETENCIA = DATE('{data_formatada}')
                OR Competencia = DATE('{data_formatada}')
                OR competencia = DATE('{data_formatada}')
                -- Tentar como STRING YYYYMMDD
                OR CAST(COMPETENCIA AS STRING) = '{competencia_filtro}'
                OR CAST(Competencia AS STRING) = '{competencia_filtro}'
                OR CAST(competencia AS STRING) = '{competencia_filtro}'
                -- Tentar como STRING YYYY-MM-DD
                OR CAST(COMPETENCIA AS STRING) = '{data_formatada}'
                OR CAST(Competencia AS STRING) = '{data_formatada}'
                OR CAST(competencia AS STRING) = '{data_formatada}'
            )
            ORDER BY 1
            """
            logger.info("=" * 60)
            logger.info(f"[FILTRO ATIVO] Consultando APENAS competencia {competencia_filtro}")
            # Determinar mês baseado na competência
            if len(competencia_filtro) == 8:
                ano_log = competencia_filtro[:4]
                mes_log = competencia_filtro[4:6]
                mes_nome = ['Janeiro', 'Fevereiro', 'Marco', 'Abril', 'Maio', 'Junho', 
                           'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'][int(mes_log)-1]
                logger.info(f"[MES] {mes_nome}/{ano_log} ({competencia_filtro[:6]})")
            logger.info("=" * 60)
        else:
            query = f"""
            SELECT *
            FROM `{PROJECT_ID}.{DATASET}.{TABELA}`
            ORDER BY 1  -- Ordena pela primeira coluna para consistência
            """
            logger.warning("[ATENCAO] Nenhum filtro de competencia configurado. Buscando TODOS os dados!")
            logger.warning("[RECOMENDADO] Configure COMPETENCIA_FILTRO no config.py para consultar mes a mes")
        
        logger.info("Executando query no BigQuery...")
        logger.info(f"Query: {query}")
        
        df = client.query(query).to_dataframe()
        logger.info(f"Dados extraídos: {len(df)} registros")
        
        if not df.empty:
            logger.info(f"Colunas extraídas: {list(df.columns)}")
            logger.info(f"Tipos de dados: {dict(df.dtypes)}")
            
            # Verificar competências nos dados extraídos
            if 'COMPETENCIA' in df.columns or 'Competencia' in df.columns or 'competencia' in df.columns:
                col_comp = 'COMPETENCIA' if 'COMPETENCIA' in df.columns else ('Competencia' if 'Competencia' in df.columns else 'competencia')
                competencias_no_df = df[col_comp].unique()
                logger.info(f"Competências encontradas nos dados: {competencias_no_df}")
        else:
            logger.warning("[AVISO] Nenhum dado encontrado no BigQuery para os criterios especificados!")
        
        return df
        
    except Exception as e:
        logger.error(f"Erro ao extrair dados do BigQuery: {str(e)}")
        raise

def get_existing_data_hash(cursor):
    """Obtém hash dos dados já existentes na tabela de destino"""
    logger = logging.getLogger(__name__)
    
    try:
        # Verificar se a tabela existe e tem dados
        cursor.execute(f"SELECT COUNT(*) FROM {SQL_TABELA_DESTINO}")
        count = cursor.fetchone()[0]
        
        if count == 0:
            logger.info("Tabela de destino está vazia")
            return None
        
        # Obter hash dos dados existentes usando uma consulta que concatena todas as colunas
        cursor.execute(f"""
            SELECT CHECKSUM_AGG(CHECKSUM(*)) 
            FROM {SQL_TABELA_DESTINO}
        """)
        
        hash_existente = cursor.fetchone()[0]
        logger.info(f"Hash dos dados existentes: {hash_existente}")
        return str(hash_existente) if hash_existente else None
        
    except Exception as e:
        logger.error(f"Erro ao obter hash dos dados existentes: {str(e)}")
        return None

def verify_destination_table_exists(cursor):
    """
    Verifica se a tabela de destino existe (NÃO CRIA TABELA, NÃO CRIA COLUNAS)
    Apenas verifica se a tabela existe e retorna True/False
    """
    logger = logging.getLogger(__name__)
    
    try:
        # Extrair schema e nome da tabela
        tabela_parts = SQL_TABELA_DESTINO.split('.')
        if len(tabela_parts) == 2:
            schema_name = tabela_parts[0]
            table_name = tabela_parts[1]
        else:
            schema_name = SQL_SCHEMA
            table_name = tabela_parts[0]
        
        # Verificar se a tabela existe (considerando schema)
        cursor.execute(f"""
            SELECT COUNT(*) 
            FROM INFORMATION_SCHEMA.TABLES 
            WHERE TABLE_SCHEMA = '{schema_name}' 
            AND TABLE_NAME = '{table_name}'
        """)
        
        exists = cursor.fetchone()[0] > 0
        
        if exists:
            logger.info(f"[OK] Tabela de destino {SQL_TABELA_DESTINO} encontrada")
            return True
        else:
            logger.error(f"[ERRO] Tabela de destino {SQL_TABELA_DESTINO} NAO encontrada!")
            logger.error("A tabela deve existir antes de executar o script.")
            raise Exception(f"Tabela {SQL_TABELA_DESTINO} não existe no banco de dados")
        
    except Exception as e:
        logger.error(f"Erro ao verificar tabela de destino: {str(e)}")
        raise

def load_data_to_sql_server(df, cursor, conn):
    """Carrega dados no SQL Server usando estratégia de inserção incremental"""
    logger = logging.getLogger(__name__)
    
    try:
        # Verificar se a tabela de destino existe (não cria tabela)
        verify_destination_table_exists(cursor)
        
        # Extrair schema e nome da tabela
        tabela_parts = SQL_TABELA_DESTINO.split('.')
        if len(tabela_parts) == 2:
            schema_name = tabela_parts[0]
            table_name = tabela_parts[1]
        else:
            schema_name = SQL_SCHEMA
            table_name = tabela_parts[0]
        
        # IMPORTANTE: Consultar APENAS colunas que JÁ EXISTEM na tabela (NÃO CRIA COLUNAS)
        # O código usa INFORMATION_SCHEMA para ler a estrutura existente
        cursor.execute(f"""
            SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = '{schema_name}'
            AND TABLE_NAME = '{table_name}'
            ORDER BY ORDINAL_POSITION
        """)
        colunas_info = cursor.fetchall()
        colunas_existentes = [row[0] for row in colunas_info]  # Apenas colunas que já existem
        
        # Criar dicionário com informações de tipo de cada coluna
        tipos_colunas = {}
        for row in colunas_info:
            col_name = row[0]
            data_type = row[1]
            tipos_colunas[col_name] = {
                'DATA_TYPE': data_type,
                'CHARACTER_MAXIMUM_LENGTH': row[2],
                'NUMERIC_PRECISION': row[3],
                'NUMERIC_SCALE': row[4]
            }
        
        # Log das colunas encontradas na tabela
        logger.info(f"Colunas encontradas na tabela {SQL_TABELA_DESTINO}: {len(colunas_existentes)} colunas")
        logger.debug(f"Lista de colunas: {colunas_existentes}")
        
        # Identificar colunas NUMERIC
        colunas_numeric = [col for col, info in tipos_colunas.items() if info['DATA_TYPE'] == 'numeric']
        if colunas_numeric:
            logger.info(f"Colunas NUMERIC encontradas: {colunas_numeric}")
        
        # Importar mapeamento explícito de campos
        try:
            from mapeamento_campos import MAPEAMENTO_CAMPOS, CAMPOS_IGNORAR
            logger.info("Usando mapeamento explícito de campos")
        except ImportError:
            MAPEAMENTO_CAMPOS = {}
            CAMPOS_IGNORAR = []
            logger.warning("Mapeamento explícito não encontrado, usando mapeamento automático")
        
        # Criar dicionário case-insensitive para verificação de colunas SQL Server
        colunas_existentes_dict = {}
        for col in colunas_existentes:
            colunas_existentes_dict[col.upper()] = col
            colunas_existentes_dict[col.lower()] = col
            colunas_existentes_dict[col] = col
        
        # IMPORTANTE: Filtrar APENAS colunas que EXISTEM na tabela de destino
        # NÃO CRIA novas colunas - apenas usa as que já existem
        # PRIMEIRO: Tentar usar mapeamento explícito
        colunas_validas = []  # Apenas colunas que existem no SQL Server
        mapeamento_colunas = {}  # Dicionário para renomear colunas do DataFrame
        colunas_inexistentes = []  # Campos do BigQuery que não têm correspondência no SQL Server
        
        for col_df in df.columns:
            # Ignorar campos que não devem ser inseridos
            if col_df in CAMPOS_IGNORAR:
                logger.debug(f"Ignorando campo {col_df} (está na lista CAMPOS_IGNORAR)")
                continue
            
            # Tentar usar mapeamento explícito primeiro
            col_sql = None
            if MAPEAMENTO_CAMPOS and col_df in MAPEAMENTO_CAMPOS:
                col_sql_nome = MAPEAMENTO_CAMPOS[col_df]
                # Verificar se a coluna existe no SQL Server
                if col_sql_nome.upper() in colunas_existentes_dict:
                    col_sql = colunas_existentes_dict[col_sql_nome.upper()]
                elif col_sql_nome.lower() in colunas_existentes_dict:
                    col_sql = colunas_existentes_dict[col_sql_nome.lower()]
                elif col_sql_nome in colunas_existentes_dict:
                    col_sql = colunas_existentes_dict[col_sql_nome]
                else:
                    logger.warning(f"Campo {col_df} mapeado para {col_sql_nome} mas coluna não existe no SQL Server")
            
            # Se não encontrou no mapeamento explícito, tentar case-insensitive
            if not col_sql:
                if col_df.upper() in colunas_existentes_dict:
                    col_sql = colunas_existentes_dict[col_df.upper()]
                elif col_df.lower() in colunas_existentes_dict:
                    col_sql = colunas_existentes_dict[col_df.lower()]
                elif col_df in colunas_existentes_dict:
                    col_sql = colunas_existentes_dict[col_df]
            
            if col_sql:
                colunas_validas.append(col_sql)
                if col_df != col_sql:
                    mapeamento_colunas[col_df] = col_sql
                    logger.debug(f"Mapeado: {col_df} -> {col_sql}")
            else:
                colunas_inexistentes.append(col_df)
        
        if colunas_inexistentes:
            logger.warning(f"Colunas do BigQuery que NÃO existem na tabela SQL Server (serão ignoradas): {colunas_inexistentes}")
            logger.info("IMPORTANTE: Essas colunas serão ignoradas. O código NÃO cria novas colunas.")
        
        logger.info(f"Colunas que serão inseridas (apenas colunas existentes): {colunas_validas}")
        
        if not colunas_validas:
            logger.error("Nenhuma coluna válida encontrada para inserção!")
            logger.error("IMPORTANTE: O código NÃO cria colunas. Verifique se a tabela tem colunas correspondentes.")
            raise Exception("Nenhuma coluna válida para inserção")
        
        # IMPORTANTE: Copiar dados ANTES de renomear para preservar valores
        df_work = df.copy()
        
        # Renomear colunas do DataFrame para corresponder aos nomes SQL Server
        if mapeamento_colunas:
            df_work = df_work.rename(columns=mapeamento_colunas)
            logger.info(f"Colunas renomeadas para corresponder ao SQL Server: {mapeamento_colunas}")
        
        # Usar apenas colunas válidas
        df_filtrado = df_work[colunas_validas].copy()
        
        # Criar dicionário com informações de tipo de cada coluna (apenas colunas válidas)
        tipos_colunas_filtrado = {col: tipos_colunas[col] for col in colunas_validas if col in tipos_colunas}
        
        # Tratar valores NaN/null para compatibilidade com SQL Server
        logger.info("Tratando valores nulos para compatibilidade com SQL Server...")
        df_filtrado = df_filtrado.where(pd.notna(df_filtrado), None)
        
        # Converter tipos de dados para compatibilidade com SQL Server
        # IMPORTANTE: Processar APENAS colunas que existem na tabela SQL Server
        logger.info("Convertendo tipos de dados e aplicando truncamento...")
        
        # PRIMEIRO: Converter datas (especialmente COMPETENCIA) para YYYYMMDD
        for col in df_filtrado.columns:
            if col not in tipos_colunas_filtrado:
                continue  # Pular colunas que não existem no SQL Server
                
            if 'datetime' in str(df_filtrado[col].dtype) or 'date' in str(df_filtrado[col].dtype).lower():
                # Para datas, converter para string no formato YYYYMMDD
                logger.debug(f"Convertendo coluna {col} de data para YYYYMMDD")
                df_filtrado[col] = pd.to_datetime(df_filtrado[col], errors='coerce').dt.strftime('%Y%m%d')
                df_filtrado[col] = df_filtrado[col].replace('NaT', None).replace('nan', None)
        
        # SEGUNDO: Converter outros tipos e aplicar truncamento
        for col in df_filtrado.columns:
            # GARANTIR que a coluna existe no SQL Server
            if col not in tipos_colunas_filtrado:
                logger.warning(f"Coluna {col} não encontrada em tipos_colunas_filtrado - será ignorada")
                continue
            
            # Verificar se a coluna é NUMERIC na tabela de destino
            is_numeric = tipos_colunas_filtrado[col]['DATA_TYPE'] == 'numeric'
            
            if is_numeric:
                # Para colunas NUMERIC, manter como float/decimal
                logger.debug(f"Coluna {col} é NUMERIC - mantendo tipo numérico")
                df_filtrado[col] = pd.to_numeric(df_filtrado[col], errors='coerce')
                df_filtrado[col] = df_filtrado[col].where(pd.notna(df_filtrado[col]), None)
            else:
                # Para todas as outras colunas (CHAR), converter para string e truncar
                # IMPORTANTE: Preservar valores válidos como "0", "1", strings não vazias
                
                # TRATAMENTO ESPECIAL para Cod_Nucleo: garantir que seja sempre inteiro
                if col == 'Cod_Nucleo':
                    # Se vier como float (ex: 1.0), converter para int primeiro
                    if 'float' in str(df_filtrado[col].dtype):
                        df_filtrado[col] = df_filtrado[col].apply(lambda x: int(x) if pd.notna(x) and x == int(x) else x)
                    # Converter para Int64 e depois para string (garante que 1 vira "1", não "1.0")
                    df_filtrado[col] = df_filtrado[col].astype('Int64').astype(str)
                    df_filtrado[col] = df_filtrado[col].replace('nan', '').replace('<NA>', '')
                # Converter para string baseado no tipo atual
                elif df_filtrado[col].dtype == 'object':
                    # Para object, converter para string preservando valores
                    df_filtrado[col] = df_filtrado[col].astype(str)
                    # Converter valores inválidos para string vazia (não None)
                    df_filtrado[col] = df_filtrado[col].replace('nan', '').replace('None', '').replace('<NA>', '')
                elif 'int' in str(df_filtrado[col].dtype):
                    # Para inteiros, converter para string preservando zeros
                    df_filtrado[col] = df_filtrado[col].astype('Int64').astype(str)
                    # Converter valores inválidos para string vazia (preservar "0", "1", etc)
                    df_filtrado[col] = df_filtrado[col].replace('nan', '').replace('<NA>', '')
                elif 'float' in str(df_filtrado[col].dtype):
                    # Para float, verificar se são números inteiros e converter para int antes de string
                    # Isso evita que 1.0 vire "1.0" ou "1."
                    def float_para_string(x):
                        if pd.isna(x) or x is None:
                            return ''
                        # Se for número inteiro (ex: 1.0), converter para int primeiro
                        if isinstance(x, (int, float)) and x == int(x):
                            return str(int(x))
                        # Caso contrário, converter normalmente
                        return str(x).replace('.0', '').replace('nan', '').replace('None', '')
                    
                    df_filtrado[col] = df_filtrado[col].apply(float_para_string)
                    df_filtrado[col] = df_filtrado[col].replace('nan', '').replace('None', '')
                
                # APLICAR TRUNCAMENTO para colunas CHAR
                max_length = tipos_colunas_filtrado[col].get('CHARACTER_MAXIMUM_LENGTH')
                if max_length and max_length > 0:
                    # Truncar valores que excedem o tamanho máximo
                    def truncar_valor(x):
                        if x is None or x == 'None' or str(x) == 'nan' or str(x) == '<NA>':
                            return ''  # Retornar string vazia ao invés de None
                        x_str = str(x).strip()
                        if len(x_str) > max_length:
                            logger.debug(f"Truncando {col}: '{x_str[:50]}...' ({len(x_str)} -> {max_length})")
                            return x_str[:max_length]
                        return x_str
                    
                    df_filtrado[col] = df_filtrado[col].apply(truncar_valor)
        
        # GARANTIR que apenas colunas válidas estão no DataFrame final
        # IMPORTANTE: Manter a ordem de colunas_validas para garantir correspondência correta
        colunas_finais = [col for col in colunas_validas if col in df_filtrado.columns]
        df_filtrado = df_filtrado[colunas_finais]
        
        logger.info(f"Colunas finais que serão inseridas: {len(colunas_finais)}")
        logger.info(f"Lista: {colunas_finais}")
        
        # Garantir que valores None sejam tratados corretamente
        # IMPORTANTE: Campos sem dados serão inseridos como string vazia ('') para CHAR e NULL para NUMERIC
        for col in df_filtrado.columns:
            # Converter apenas valores realmente NaN/NaT
            # Para campos CHAR: converter para string vazia ''
            # Para campos NUMERIC: manter como None (será tratado na inserção)
            if col in tipos_colunas_filtrado:
                is_numeric = tipos_colunas_filtrado[col]['DATA_TYPE'] == 'numeric'
                if is_numeric:
                    # Campos NUMERIC: manter None para valores ausentes
                    df_filtrado[col] = df_filtrado[col].where(pd.notna(df_filtrado[col]), None)
                else:
                    # Campos CHAR: converter valores ausentes para string vazia
                    df_filtrado[col] = df_filtrado[col].where(pd.notna(df_filtrado[col]), '')
                    # Também converter strings inválidas para vazias
                    if df_filtrado[col].dtype == 'object':
                        mask_invalido = df_filtrado[col].isin(['None', 'nan', '<NA>', None])
                        df_filtrado.loc[mask_invalido, col] = ''
        
        # Verificar se há coluna COMPETENCIA para evitar duplicatas
        tem_competencia = 'COMPETENCIA' in colunas_validas
        
        if tem_competencia:
            # Obter competências já existentes na tabela
            logger.info("Verificando competências já existentes na tabela...")
            try:
                cursor.execute(f"SELECT DISTINCT COMPETENCIA FROM {SQL_TABELA_DESTINO}")
                competencias_existentes = set(str(row[0]).strip() if row[0] else '' for row in cursor.fetchall())
                competencias_existentes.discard('')  # Remover strings vazias
                
                if competencias_existentes:
                    logger.info(f"Competências já existentes encontradas: {len(competencias_existentes)}")
                    # Garantir que COMPETENCIA seja string para comparação
                    df_filtrado['COMPETENCIA'] = df_filtrado['COMPETENCIA'].astype(str).str.strip()
                    # Filtrar dados que já existem (mesma COMPETENCIA)
                    df_antes = len(df_filtrado)
                    df_filtrado = df_filtrado[~df_filtrado['COMPETENCIA'].isin(competencias_existentes)]
                    df_depois = len(df_filtrado)
                    logger.info(f"Filtrados: {df_antes} -> {df_depois} registros (removidos {df_antes - df_depois} duplicados por COMPETENCIA)")
                else:
                    logger.info("Nenhuma competência existente encontrada. Todos os dados serão inseridos.")
            except Exception as e:
                logger.warning(f"Erro ao verificar competências existentes: {str(e)}. Continuando com inserção...")
            
            if len(df_filtrado) == 0:
                logger.info("Todos os dados para essas competências já existem na tabela. Nenhuma inserção necessária.")
                return 0
        
        # Verificação adicional de hash (apenas se não houver COMPETENCIA)
        if not tem_competencia:
            hash_existente = get_existing_data_hash(cursor)
            hash_novos = generate_data_hash(df_filtrado)
            
            if hash_existente == hash_novos:
                logger.info("Dados já estão atualizados na tabela de destino. Nenhuma inserção necessária.")
                return 0
        
        # Preparar dados para inserção usando colunas_finais (ordem correta)
        colunas = ",".join([f"[{col}]" for col in colunas_finais])  # Adicionar colchetes para nomes de colunas
        placeholders = ",".join(["?"] * len(colunas_finais))
        
        # Usar INSERT direto na tabela existente
        insert_sql = f"INSERT INTO {SQL_TABELA_DESTINO} ({colunas}) VALUES ({placeholders})"
        
        logger.info(f"SQL de inserção preparado para {len(colunas_finais)} colunas")
        
        # Inserir dados em lotes
        registros_inseridos = 0
        total_registros = len(df_filtrado)
        max_tentativas_reconexao = 3
        
        # Garantir que colunas_finais está definida e na ordem correta
        if 'colunas_finais' not in locals():
            colunas_finais = [col for col in colunas_validas if col in df_filtrado.columns]
        
        logger.info(f"Iniciando inserção de {total_registros} registros na tabela {SQL_TABELA_DESTINO}...")
        logger.info(f"Colunas na ordem correta: {len(colunas_finais)} colunas")
        
        for start in range(0, total_registros, BATCH_SIZE):
            batch = df_filtrado.iloc[start:start+BATCH_SIZE]
            tentativa = 0
            sucesso = False
            
            while tentativa < max_tentativas_reconexao and not sucesso:
                try:
                    # Verificar se conexão ainda está ativa
                    try:
                        cursor.execute("SELECT 1")
                    except:
                        logger.warning(f"Conexão perdida. Reconectando... (tentativa {tentativa + 1})")
                        conn.close()
                        conn = get_sql_connection()
                        cursor = conn.cursor()
                        # Recriar informações da tabela após reconexão
                        cursor.execute(f"""
                            SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE
                            FROM INFORMATION_SCHEMA.COLUMNS 
                            WHERE TABLE_SCHEMA = '{schema_name}'
                            AND TABLE_NAME = '{table_name}'
                            ORDER BY ORDINAL_POSITION
                        """)
                        colunas_info = cursor.fetchall()
                        tipos_colunas = {}
                        for row in colunas_info:
                            tipos_colunas[row[0]] = {
                                'DATA_TYPE': row[1],
                                'CHARACTER_MAXIMUM_LENGTH': row[2],
                                'NUMERIC_PRECISION': row[3],
                                'NUMERIC_SCALE': row[4]
                            }
                        tipos_colunas_filtrado = {col: tipos_colunas[col] for col in colunas_validas if col in tipos_colunas}
                    
                    # Converter batch para lista de tuplas, tratando valores None e tipos corretos
                    # IMPORTANTE: Garantir que as colunas do batch estão na mesma ordem de colunas_finais
                    batch_colunas_ordenadas = [col for col in colunas_finais if col in batch.columns]
                    batch = batch[batch_colunas_ordenadas]
                    
                    batch_data = []
                    for _, row in batch.iterrows():
                        row_data = []
                        for idx, value in enumerate(row):
                            col_name = batch_colunas_ordenadas[idx]
                            
                            # Verificar se é coluna NUMERIC
                            is_numeric = col_name in tipos_colunas_filtrado and tipos_colunas_filtrado[col_name]['DATA_TYPE'] == 'numeric'
                            
                            # Verificar se valor está vazio ou inválido
                            is_empty = (pd.isna(value) or 
                                       value is None or 
                                       (isinstance(value, str) and value.strip() in ['', 'None', 'nan', '<NA>']))
                            
                            if is_empty:
                                # Campos sem dados: NUMERIC = NULL, CHAR = string vazia
                                if is_numeric:
                                    row_data.append(None)  # NULL para campos numéricos
                                else:
                                    row_data.append('')  # String vazia para campos CHAR
                            elif is_numeric:
                                # Para colunas NUMERIC, manter como float/decimal
                                try:
                                    num_value = float(value) if value is not None else None
                                    row_data.append(num_value)
                                except (ValueError, TypeError):
                                    row_data.append(None)
                            else:
                                # Para colunas CHAR, garantir que seja string
                                str_value = str(value).strip()
                                # Remover 'None' ou 'nan' como string - substituir por string vazia
                                if str_value in ['None', 'nan', '<NA>']:
                                    row_data.append('')  # String vazia ao invés de None
                                else:
                                    row_data.append(str_value)
                        batch_data.append(tuple(row_data))
                    
                    cursor.executemany(insert_sql, batch_data)
                    cursor.commit()
                    registros_inseridos += len(batch)
                    sucesso = True
                    
                    progress = (registros_inseridos / total_registros) * 100
                    logger.info(f"Progresso: {registros_inseridos}/{total_registros} registros inseridos ({progress:.1f}%)")
                    
                except pyodbc.OperationalError as e:
                    # Erro de conexão - tentar reconectar
                    tentativa += 1
                    error_code = str(e)
                    if '10053' in error_code or '08S01' in error_code or 'comunicação' in error_code.lower():
                        logger.warning(f"Erro de conexão no lote {start//BATCH_SIZE + 1} (tentativa {tentativa}/{max_tentativas_reconexao}): {str(e)}")
                        if tentativa < max_tentativas_reconexao:
                            logger.info("Tentando reconectar...")
                            try:
                                cursor.close()
                            except:
                                pass
                            try:
                                conn.close()
                            except:
                                pass
                            import time
                            time.sleep(2)  # Aguardar 2 segundos antes de reconectar
                            # Reconectar
                            try:
                                conn.close()
                            except:
                                pass
                            conn = get_sql_connection()
                            cursor = conn.cursor()
                            # Recriar informações da tabela após reconexão
                            cursor.execute(f"""
                                SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE
                                FROM INFORMATION_SCHEMA.COLUMNS 
                                WHERE TABLE_SCHEMA = '{schema_name}'
                                AND TABLE_NAME = '{table_name}'
                                ORDER BY ORDINAL_POSITION
                            """)
                            colunas_info = cursor.fetchall()
                            tipos_colunas = {}
                            for row in colunas_info:
                                tipos_colunas[row[0]] = {
                                    'DATA_TYPE': row[1],
                                    'CHARACTER_MAXIMUM_LENGTH': row[2],
                                    'NUMERIC_PRECISION': row[3],
                                    'NUMERIC_SCALE': row[4]
                                }
                            tipos_colunas_filtrado = {col: tipos_colunas[col] for col in colunas_validas if col in tipos_colunas}
                            continue
                        else:
                            logger.error(f"Falha ao reconectar após {max_tentativas_reconexao} tentativas")
                            raise
                    else:
                        raise
                        
                except pyodbc.IntegrityError as e:
                    logger.warning(f"Alguns registros podem ser duplicados no lote {start//BATCH_SIZE + 1}: {str(e)}")
                    # Continuar com o próximo lote
                    try:
                        cursor.rollback()
                    except:
                        pass
                    sucesso = True  # Marcar como sucesso para continuar
                    continue
                    
                except Exception as e:
                    tentativa += 1
                    logger.error(f"Erro ao inserir lote {start//BATCH_SIZE + 1} (tentativa {tentativa}): {str(e)}")
                    if tentativa >= max_tentativas_reconexao:
                        try:
                            cursor.rollback()
                        except:
                            pass
                        raise
                    else:
                        import time
                        time.sleep(1)
                        continue
        
        logger.info(f"Total de {registros_inseridos} registros inseridos com sucesso!")
        return registros_inseridos
        
    except Exception as e:
        logger.error(f"Erro ao carregar dados no SQL Server: {str(e)}")
        raise

def update_control_table(cursor, tabela_origem, numero_linhas, hash_dados, status='SUCESSO'):
    """Atualiza a tabela de controle com informações da execução"""
    logger = logging.getLogger(__name__)
    
    try:
        now = datetime.now()
        
        insert_sql = f"""
        INSERT INTO {SQL_TABELA_CONTROLE} 
        (tabela_origem, ultima_execucao, numero_linhas_importadas, hash_dados, status_execucao)
        VALUES (?, ?, ?, ?, ?)
        """
        
        cursor.execute(insert_sql, (tabela_origem, now, numero_linhas, hash_dados, status))
        cursor.commit()
        
        logger.info(f"Registro de controle atualizado: {tabela_origem} - {numero_linhas} linhas - {status}")
        
    except Exception as e:
        logger.error(f"Erro ao atualizar tabela de controle: {str(e)}")
        raise

def main():
    logger = setup_logging()
    logger.info("=" * 60)
    logger.info("INICIANDO CARGA INCREMENTAL BIGQUERY -> SQL SERVER")
    logger.info("=" * 60)
    
    logger.info(f"Ambiente SQL Server: SISOPEC_HOMOL")
    logger.info(f"Servidor: {SQL_SERVER}:{SQL_PORT if SQL_PORT else 'padrão'}")
    logger.info(f"Database: {SQL_DATABASE}")
    logger.info(f"Schema: {SQL_SCHEMA}")
    logger.info(f"Tabela Destino: {SQL_TABELA_DESTINO}")
    
    # Informar filtro de competência se configurado
    competencia_info = "Nenhum filtro (buscará todos os dados)"
    if hasattr(config, 'COMPETENCIA_FILTRO') and config.COMPETENCIA_FILTRO:
        competencia_info = f"Competência específica: {config.COMPETENCIA_FILTRO}"
    elif hasattr(config, 'COMPETENCIA_AUTO') and config.COMPETENCIA_AUTO:
        from datetime import datetime
        competencia_info = f"Competência automática (mês atual): {datetime.now().strftime('%Y%m01')}"
    
    logger.info(f"Filtro de Competência: {competencia_info}")
    logger.info("=" * 60)
    
    conn_sql = None
    cursor_sql = None
    
    try:
        # Conectar ao SQL Server
        logger.info("Conectando ao SQL Server...")
        conn_sql = get_sql_connection()
        cursor_sql = conn_sql.cursor()
        
        # Criar tabela de controle se não existir
        logger.info("Verificando/criando tabela de controle...")
        create_control_table(cursor_sql)
        
        # Obter informações da última execução
        tabela_origem = f"{PROJECT_ID}.{DATASET}.{TABELA}"
        logger.info(f"Verificando última execução para: {tabela_origem}")
        ultima_execucao = get_last_execution(cursor_sql, tabela_origem)
        
        if ultima_execucao:
            logger.info(f"Última execução: {ultima_execucao['ultima_execucao']}")
            logger.info(f"Última importação: {ultima_execucao['numero_linhas_importadas']} linhas")
            logger.info(f"Hash anterior: {ultima_execucao['hash_dados']}")
        else:
            logger.info("Primeira execução para esta tabela")
        
        # Extrair dados do BigQuery
        logger.info("Extraindo dados do BigQuery...")
        df = extract_data_from_bigquery()
        
        if df.empty:
            logger.info("Nenhum dado encontrado no BigQuery")
            numero_linhas = 0
            hash_dados = None
        else:
            # Gerar hash dos dados
            logger.info("Gerando hash dos dados...")
            hash_dados = generate_data_hash(df)
            logger.info(f"Hash gerado: {hash_dados}")
            
            # Carregar dados no SQL Server (inserção incremental)
            logger.info("Carregando dados no SQL Server (inserção incremental)...")
            numero_linhas = load_data_to_sql_server(df, cursor_sql, conn_sql)
        
        # Atualizar tabela de controle
        logger.info("Atualizando tabela de controle...")
        update_control_table(cursor_sql, tabela_origem, numero_linhas, hash_dados, 'SUCESSO')
        
        logger.info("=" * 60)
        logger.info("CARGA INCREMENTAL FINALIZADA COM SUCESSO!")
        logger.info(f"Total de registros inseridos: {numero_linhas}")
        logger.info(f"Hash dos dados: {hash_dados}")
        logger.info("=" * 60)
        
        return True
        
    except Exception as e:
        logger.error(f"Erro durante a execução: {str(e)}")
        logger.error(f"Tipo do erro: {type(e).__name__}")
        
        # Registrar erro na tabela de controle
        try:
            if cursor_sql:
                update_control_table(cursor_sql, tabela_origem, 0, None, 'ERRO')
        except:
            pass
        
        return False
        
    finally:
        try:
            if cursor_sql:
                cursor_sql.close()
            if conn_sql:
                conn_sql.close()
                logger.info("Conexões fechadas.")
        except Exception as e:
            logger.error(f"Erro ao fechar conexões: {str(e)}")

if __name__ == "__main__":
    sucesso = main()
    if sucesso:
        print("Carga incremental concluída com sucesso!")
        sys.exit(0)
    else:
        print("Carga incremental encerrada devido a erro.")
        sys.exit(1)
