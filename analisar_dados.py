"""
Script unificado para análise de dados de qualquer competência (mês)
Compara BigQuery vs SQL Server e fornece estatísticas detalhadas
Execute: python analisar_dados.py [competencia]
Exemplo: python analisar_dados.py 20250801
Se não informar competência, usa a do config.py
"""

import pandas as pd
from google.cloud import bigquery
import pyodbc
import config
import sys
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')

def get_competencia():
    """Obtém competência do parâmetro ou do config.py"""
    if len(sys.argv) > 1:
        competencia = sys.argv[1].strip()
        if len(competencia) == 8 and competencia.isdigit():
            return competencia
        else:
            print(f"[ERRO] Competência inválida: {competencia}")
            print("Formato esperado: YYYYMMDD (ex: 20250801)")
            sys.exit(1)
    else:
        # Usar do config.py
        if hasattr(config, 'COMPETENCIA_FILTRO') and config.COMPETENCIA_FILTRO:
            return str(config.COMPETENCIA_FILTRO).strip()
        else:
            print("[ERRO] Nenhuma competência informada e config.py não tem COMPETENCIA_FILTRO")
            print("Use: python analisar_dados.py 20250801")
            sys.exit(1)

def formatar_mes(competencia):
    """Formata competência para exibição"""
    ano = competencia[:4]
    mes = competencia[4:6]
    mes_nome = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 
                'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'][int(mes)-1]
    return f"{mes_nome}/{ano} ({competencia[:6]})"

def get_sql_connection():
    """Conecta ao SQL Server"""
    SQL_CONFIG = config.get_sql_config()
    server_string = f"{SQL_CONFIG['server']},{SQL_CONFIG['port']}"
    conn_str = (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={server_string};"
        f"DATABASE={SQL_CONFIG['database']};"
        f"UID={SQL_CONFIG['user']};"
        f"PWD={SQL_CONFIG['password']};"
        f"TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str, timeout=120)

def consultar_bigquery(competencia):
    """Consulta BigQuery e retorna quantidade de linhas"""
    try:
        ano = competencia[:4]
        mes = competencia[4:6]
        dia = competencia[6:8]
        data_formatada = f"{ano}-{mes}-{dia}"
        
        client = bigquery.Client.from_service_account_json(config.GCP_KEY_PATH)
        
        query = f"""
        SELECT COUNT(*) as total
        FROM `{config.PROJECT_ID}.{config.DATASET}.{config.TABELA}`
        WHERE (
            COMPETENCIA = DATE('{data_formatada}')
            OR CAST(COMPETENCIA AS STRING) = '{competencia}'
            OR CAST(COMPETENCIA AS STRING) = '{data_formatada}'
        )
        """
        
        result = client.query(query).to_dataframe()
        return result.iloc[0]['total'] if not result.empty else 0
    except Exception as e:
        print(f"[ERRO] Erro ao consultar BigQuery: {str(e)}")
        return None

def consultar_sql_server(competencia):
    """Consulta SQL Server e retorna quantidade de linhas"""
    try:
        conn = get_sql_connection()
        cursor = conn.cursor()
        
        query = f"SELECT COUNT(*) FROM {config.SQL_TABELA_DESTINO} WHERE Competencia = '{competencia}'"
        cursor.execute(query)
        total = cursor.fetchone()[0]
        conn.close()
        return total
    except Exception as e:
        print(f"[ERRO] Erro ao consultar SQL Server: {str(e)}")
        return None

# ============================
# INÍCIO DA ANÁLISE
# ============================
competencia = get_competencia()
mes_formatado = formatar_mes(competencia)

print("=" * 100)
print(f"ANÁLISE DE DADOS - {mes_formatado}")
print(f"Competência: {competencia}")
print("=" * 100)

# ============================
# 1. COMPARAÇÃO BIGQUERY vs SQL SERVER
# ============================
print(f"\n[1/9] Comparando BigQuery vs SQL Server...")
print("-" * 100)

print("Consultando BigQuery...")
total_bq = consultar_bigquery(competencia)

print("Consultando SQL Server...")
total_sql = consultar_sql_server(competencia)

if total_bq is not None and total_sql is not None:
    print(f"\n{'='*100}")
    print("COMPARAÇÃO DE QUANTIDADE DE REGISTROS:")
    print(f"{'='*100}")
    print(f"  BigQuery:    {total_bq:>15,} registros")
    print(f"  SQL Server:  {total_sql:>15,} registros")
    
    diferenca = total_bq - total_sql
    percentual = (total_sql / total_bq * 100) if total_bq > 0 else 0
    
    print(f"\n  Diferença:   {diferenca:>15,} registros")
    print(f"  Percentual:  {percentual:>14.2f}% dos dados do BigQuery estão no SQL Server")
    
    if diferenca == 0:
        print(f"\n  [OK] Quantidades idênticas! Todos os dados foram migrados.")
    elif diferenca > 0:
        print(f"\n  [ATENÇÃO] Faltam {diferenca:,} registros no SQL Server")
    else:
        print(f"\n  [ATENÇÃO] SQL Server tem {abs(diferenca):,} registros a mais que BigQuery")
else:
    print("[ERRO] Não foi possível comparar as quantidades")
    if total_bq is None:
        print("  - Erro ao consultar BigQuery")
    if total_sql is None:
        print("  - Erro ao consultar SQL Server")

# ============================
# 2. ANÁLISE NO SQL SERVER
# ============================
try:
    conn = get_sql_connection()
    cursor = conn.cursor()
    
    print(f"\n[2/9] Contando registros totais no SQL Server...")
    cursor.execute(f"SELECT COUNT(*) FROM {config.SQL_TABELA_DESTINO} WHERE Competencia = '{competencia}'")
    total_registros = cursor.fetchone()[0]
    print(f"[OK] Total de registros: {total_registros:,}")
    
    if total_registros == 0:
        print("\n[AVISO] Nenhum registro encontrado no SQL Server para esta competência!")
        print("Execute o script bq2sql_full_load.py para importar os dados.")
        conn.close()
        sys.exit(0)
    
    # ============================
    # 3. CAMPOS NULL/VAZIOS
    # ============================
    print(f"\n[3/9] Analisando campos NULL/vazios...")
    cursor.execute(f"""
        SELECT 
            COUNT(*) as total,
            SUM(CASE WHEN Id_Rede IS NULL OR Id_Rede = '' THEN 1 ELSE 0 END) as id_rede_null,
            SUM(CASE WHEN Cod_Empresa IS NULL THEN 1 ELSE 0 END) as cod_empresa_null,
            SUM(CASE WHEN Cod_Praca_Venda IS NULL OR Cod_Praca_Venda = '' THEN 1 ELSE 0 END) as praca_venda_null,
            SUM(CASE WHEN Contato IS NULL OR Contato = '' THEN 1 ELSE 0 END) as contato_null,
            SUM(CASE WHEN Mne_Exibidora IS NULL OR Mne_Exibidora = '' THEN 1 ELSE 0 END) as exibidora_null,
            SUM(CASE WHEN Mne_Mercado IS NULL OR Mne_Mercado = '' THEN 1 ELSE 0 END) as mercado_null,
            SUM(CASE WHEN Mne_Programa IS NULL OR Mne_Programa = '' THEN 1 ELSE 0 END) as programa_null,
            SUM(CASE WHEN Vl_Faturado IS NULL THEN 1 ELSE 0 END) as vl_faturado_null,
            SUM(CASE WHEN Vl_Liquido IS NULL THEN 1 ELSE 0 END) as vl_liquido_null
        FROM {config.SQL_TABELA_DESTINO}
        WHERE Competencia = '{competencia}'
    """)
    
    stats_null = cursor.fetchone()
    total = stats_null[0]
    
    print(f"\nCampos NULL/Vazios:")
    print(f"  Id_Rede:           {stats_null[1]:>6,} ({stats_null[1]/total*100:>5.1f}%)")
    print(f"  Cod_Empresa:       {stats_null[2]:>6,} ({stats_null[2]/total*100:>5.1f}%)")
    print(f"  Cod_Praca_Venda:   {stats_null[3]:>6,} ({stats_null[3]/total*100:>5.1f}%)")
    print(f"  Contato:           {stats_null[4]:>6,} ({stats_null[4]/total*100:>5.1f}%)")
    print(f"  Mne_Exibidora:     {stats_null[5]:>6,} ({stats_null[5]/total*100:>5.1f}%)")
    print(f"  Mne_Mercado:       {stats_null[6]:>6,} ({stats_null[6]/total*100:>5.1f}%)")
    print(f"  Mne_Programa:      {stats_null[7]:>6,} ({stats_null[7]/total*100:>5.1f}%)")
    print(f"  Vl_Faturado:       {stats_null[8]:>6,} ({stats_null[8]/total*100:>5.1f}%)")
    print(f"  Vl_Liquido:        {stats_null[9]:>6,} ({stats_null[9]/total*100:>5.1f}%)")
    
    # ============================
    # 4. VALORES FINANCEIROS
    # ============================
    print(f"\n[4/9] Analisando valores financeiros...")
    cursor.execute(f"""
        SELECT 
            COUNT(*) as total,
            SUM(Vl_Faturado) as total_faturado,
            AVG(Vl_Faturado) as media_faturado,
            MIN(Vl_Faturado) as min_faturado,
            MAX(Vl_Faturado) as max_faturado,
            SUM(Vl_Liquido) as total_liquido,
            AVG(Vl_Liquido) as media_liquido,
            SUM(Vl_Comissao) as total_comissao
        FROM {config.SQL_TABELA_DESTINO}
        WHERE Competencia = '{competencia}'
        AND Vl_Faturado IS NOT NULL
    """)
    
    stats_fin = cursor.fetchone()
    print(f"\nValores Financeiros:")
    print(f"  Total Faturado:    R$ {stats_fin[1]:>15,.2f}")
    print(f"  Media Faturado:    R$ {stats_fin[2]:>15,.2f}")
    print(f"  Min Faturado:      R$ {stats_fin[3]:>15,.2f}")
    print(f"  Max Faturado:      R$ {stats_fin[4]:>15,.2f}")
    print(f"  Total Liquido:     R$ {stats_fin[5]:>15,.2f}")
    print(f"  Media Liquido:     R$ {stats_fin[6]:>15,.2f}")
    print(f"  Total Comissao:    R$ {stats_fin[7]:>15,.2f}")
    
    # ============================
    # 5. DISTRIBUIÇÃO POR REDE
    # ============================
    print(f"\n[5/9] Analisando distribuição por Rede...")
    cursor.execute(f"""
        SELECT 
            Id_Rede,
            COUNT(*) as quantidade,
            SUM(Vl_Faturado) as total_faturado
        FROM {config.SQL_TABELA_DESTINO}
        WHERE Competencia = '{competencia}'
        AND Id_Rede IS NOT NULL AND Id_Rede != ''
        GROUP BY Id_Rede
        ORDER BY quantidade DESC
    """)
    
    redes = cursor.fetchall()
    print(f"\nTop 10 Redes por Quantidade:")
    for i, rede in enumerate(redes[:10], 1):
        print(f"  {i:2}. {rede[0]:<10} | {rede[1]:>8,} registros | R$ {rede[2]:>15,.2f}")
    
    # ============================
    # 6. DISTRIBUIÇÃO POR EMPRESA
    # ============================
    print(f"\n[6/9] Analisando distribuição por Empresa...")
    cursor.execute(f"""
        SELECT 
            Cod_Empresa,
            COUNT(*) as quantidade,
            SUM(Vl_Faturado) as total_faturado
        FROM {config.SQL_TABELA_DESTINO}
        WHERE Competencia = '{competencia}'
        AND Cod_Empresa IS NOT NULL
        GROUP BY Cod_Empresa
        ORDER BY quantidade DESC
    """)
    
    empresas = cursor.fetchall()
    print(f"\nTop 10 Empresas por Quantidade:")
    for i, emp in enumerate(empresas[:10], 1):
        print(f"  {i:2}. Empresa {emp[0]:<5} | {emp[1]:>8,} registros | R$ {emp[2]:>15,.2f}")
    
    # ============================
    # 7. DISTRIBUIÇÃO POR PROGRAMA
    # ============================
    print(f"\n[7/9] Analisando distribuição por Programa...")
    cursor.execute(f"""
        SELECT 
            Mne_Programa,
            COUNT(*) as quantidade,
            SUM(Vl_Faturado) as total_faturado
        FROM {config.SQL_TABELA_DESTINO}
        WHERE Competencia = '{competencia}'
        AND Mne_Programa IS NOT NULL AND Mne_Programa != ''
        GROUP BY Mne_Programa
        ORDER BY quantidade DESC
    """)
    
    programas = cursor.fetchall()
    print(f"\nTop 10 Programas por Quantidade:")
    for i, prog in enumerate(programas[:10], 1):
        print(f"  {i:2}. {prog[0]:<20} | {prog[1]:>8,} registros | R$ {prog[2]:>15,.2f}")
    
    # ============================
    # 8. DISTRIBUIÇÃO POR MERCADO
    # ============================
    print(f"\n[8/9] Analisando distribuição por Mercado...")
    cursor.execute(f"""
        SELECT 
            Mne_Mercado,
            COUNT(*) as quantidade,
            SUM(Vl_Faturado) as total_faturado
        FROM {config.SQL_TABELA_DESTINO}
        WHERE Competencia = '{competencia}'
        AND Mne_Mercado IS NOT NULL AND Mne_Mercado != ''
        GROUP BY Mne_Mercado
        ORDER BY quantidade DESC
    """)
    
    mercados = cursor.fetchall()
    print(f"\nTop 10 Mercados por Quantidade:")
    for i, merc in enumerate(mercados[:10], 1):
        print(f"  {i:2}. {merc[0]:<20} | {merc[1]:>8,} registros | R$ {merc[2]:>15,.2f}")
    
    # ============================
    # 9. AMOSTRA DE DADOS
    # ============================
    print(f"\n[9/9] Analisando amostra de dados...")
    cursor.execute(f"""
        SELECT TOP 5
            Competencia,
            Id_Rede,
            Cod_Empresa,
            Cod_Praca_Venda,
            Contato,
            Mne_Programa,
            Mne_Mercado,
            Vl_Faturado,
            Vl_Liquido,
            Data_Veiculacao
        FROM {config.SQL_TABELA_DESTINO}
        WHERE Competencia = '{competencia}'
        ORDER BY Cod_RP, Seq_Linha
    """)
    
    colunas = [column[0] for column in cursor.description]
    amostra = cursor.fetchall()
    
    print(f"\nAmostra de 5 registros:")
    print("-" * 100)
    print(f"{'Competencia':<12} | {'Rede':<6} | {'Emp':<4} | {'Praca':<6} | {'Contato':<12} | {'Programa':<15} | {'Mercado':<10} | {'Faturado':<12} | {'Liquido':<12}")
    print("-" * 100)
    for row in amostra:
        print(f"{str(row[0]):<12} | {str(row[1]):<6} | {str(row[2]):<4} | {str(row[3]):<6} | {str(row[4]):<12} | {str(row[5]):<15} | {str(row[6]):<10} | R$ {row[7]:>10,.2f} | R$ {row[8]:>10,.2f}")
    
    conn.close()
    
    # ============================
    # RESUMO FINAL
    # ============================
    print(f"\n{'='*100}")
    print("RESUMO DA ANÁLISE:")
    print(f"{'='*100}")
    print(f"\nCompetência: {mes_formatado}")
    print(f"Total de Registros no SQL Server: {total_registros:,}")
    if total_bq is not None:
        print(f"Total de Registros no BigQuery: {total_bq:,}")
        if total_bq > 0:
            print(f"Percentual migrado: {(total_sql/total_bq*100):.2f}%")
    print(f"Registros com valores financeiros: {stats_fin[0]:,}")
    print(f"Total Faturado: R$ {stats_fin[1]:,.2f}")
    print(f"Total Liquido: R$ {stats_fin[5]:,.2f}")
    
    # Calcular qualidade dos dados
    campos_com_dados = sum([
        total - stats_null[1],  # Id_Rede
        total - stats_null[2],   # Cod_Empresa
        total - stats_null[3],   # Cod_Praca_Venda
        total - stats_null[4],   # Contato
        total - stats_null[5],   # Mne_Exibidora
    ])
    total_campos_esperados = total * 5
    qualidade = (campos_com_dados / total_campos_esperados) * 100
    
    print(f"\nQualidade dos Dados:")
    print(f"  Campos preenchidos: {qualidade:.1f}%")
    
    if qualidade >= 95:
        print(f"  Status: EXCELENTE")
    elif qualidade >= 80:
        print(f"  Status: BOM")
    elif qualidade >= 60:
        print(f"  Status: REGULAR")
    else:
        print(f"  Status: PRECISA ATENÇÃO")
    
    print(f"\n{'='*100}")
    print("ANÁLISE CONCLUÍDA!")
    print(f"{'='*100}")
    
except Exception as e:
    print(f"\n[ERRO] {str(e)}")
    import traceback
    traceback.print_exc()

