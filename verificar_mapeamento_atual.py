"""
Verificar como os campos estão sendo mapeados atualmente
e o que acontecerá após adicionar o mapeamento
"""

from google.cloud import bigquery
import config
import pandas as pd
import pyodbc

def get_sql_connection(server_config):
    """Cria conexão com SQL Server"""
    server_string = f"{server_config['server']},{server_config['port']}"
    connection_string = (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={server_string};"
        f"DATABASE={server_config['database']};"
        f"UID={server_config['user']};"
        f"PWD={server_config['password']};"
        f"Connection Timeout=120;"
        f"TrustServerCertificate=yes"
    )
    return pyodbc.connect(connection_string)

def main():
    print("="*100)
    print("ANÁLISE: ADICIONAR MAPEAMENTO RESOLVERÁ O PROBLEMA?")
    print("="*100)
    
    # 1. Verificar dados no BigQuery
    print("\n" + "="*100)
    print("1. DADOS NO BIGQUERY")
    print("="*100)
    
    client = bigquery.Client.from_service_account_json(config.GCP_KEY_PATH)
    competencia = config.COMPETENCIA_FILTRO
    
    ano = competencia[:4]
    mes = competencia[4:6]
    dia = competencia[6:8]
    data_formatada = f"{ano}-{mes}-{dia}"
    
    query = f"""
    SELECT 
        mne_endereco_agencia,
        endereco_agencia,
        COMPETENCIA,
        cod_rp,
        seq_linha,
        cd_empresa,
        nucleo
    FROM `{config.PROJECT_ID}.{config.DATASET}.{config.TABELA}`
    WHERE (
        COMPETENCIA = DATE('{data_formatada}')
        OR CAST(COMPETENCIA AS STRING) = '{competencia}'
    )
    AND nucleo IS NOT NULL
    ORDER BY cod_rp, seq_linha
    LIMIT 100
    """
    
    df_bq = client.query(query).to_dataframe()
    
    print(f"\nTotal de registros no BigQuery: {len(df_bq)}")
    
    # Limpar espaços
    df_bq['mne_endereco_agencia'] = df_bq['mne_endereco_agencia'].astype(str).str.strip()
    df_bq['endereco_agencia'] = df_bq['endereco_agencia'].astype(str).str.strip()
    
    # Filtrar valores vazios
    df_bq = df_bq[(df_bq['mne_endereco_agencia'] != '') | (df_bq['endereco_agencia'] != '')]
    
    print(f"Registros com valores preenchidos: {len(df_bq)}")
    
    print("\nValores únicos em mne_endereco_agencia:")
    valores_mne = df_bq['mne_endereco_agencia'].unique()
    for val in sorted([v for v in valores_mne if v]):
        count = (df_bq['mne_endereco_agencia'] == val).sum()
        print(f"  - '{val}': {count} ocorrências")
    
    print("\nValores únicos em endereco_agencia:")
    valores_end = df_bq['endereco_agencia'].unique()
    for val in sorted([v for v in valores_end if v])[:10]:
        count = (df_bq['endereco_agencia'] == val).sum()
        print(f"  - '{val}': {count} ocorrências")
    
    # 2. Verificar dados em HOMOL
    print("\n" + "="*100)
    print("2. DADOS EM HOMOLOGAÇÃO")
    print("="*100)
    
    config_homol = config.get_sql_config_homol()
    conn_homol = get_sql_connection(config_homol)
    cursor_homol = conn_homol.cursor()
    
    query_homol = f"""
    SELECT 
        Logradouro_Agencia,
        Endereco_Agencia,
        COMPETENCIA,
        Cod_Rp,
        Seq_Linha,
        Cod_Empresa,
        Cod_Nucleo
    FROM {config_homol['tabela_destino']}
    WHERE COMPETENCIA = '{competencia}'
    ORDER BY Cod_Rp, Seq_Linha
    """
    
    cursor_homol.execute(query_homol)
    colunas_homol = [desc[0] for desc in cursor_homol.description]
    dados_homol = cursor_homol.fetchall()
    df_homol = pd.DataFrame([tuple(row) for row in dados_homol], columns=colunas_homol)
    
    print(f"\nTotal de registros em HOMOL: {len(df_homol)}")
    
    if len(df_homol) > 0:
        df_homol['Logradouro_Agencia'] = df_homol['Logradouro_Agencia'].astype(str).str.strip()
        df_homol['Endereco_Agencia'] = df_homol['Endereco_Agencia'].astype(str).str.strip()
        
        print("\nValores únicos em Logradouro_Agencia (HOMOL):")
        valores_log_homol = df_homol['Logradouro_Agencia'].unique()
        for val in sorted([v for v in valores_log_homol if v and v != 'None']):
            count = (df_homol['Logradouro_Agencia'] == val).sum()
            print(f"  - '{val}': {count} ocorrências")
        
        print("\nValores únicos em Endereco_Agencia (HOMOL):")
        valores_end_homol = df_homol['Endereco_Agencia'].unique()
        for val in sorted([v for v in valores_end_homol if v and v != 'None']):
            count = (df_homol['Endereco_Agencia'] == val).sum()
            print(f"  - '{val}': {count} ocorrências")
    
    # 3. Verificar dados em PROD
    print("\n" + "="*100)
    print("3. DADOS EM PRODUÇÃO")
    print("="*100)
    
    config_prod = config.get_sql_config_prod()
    conn_prod = get_sql_connection(config_prod)
    cursor_prod = conn_prod.cursor()
    
    query_prod = f"""
    SELECT 
        Logradouro_Agencia,
        Endereco_Agencia,
        COMPETENCIA,
        Cod_Rp,
        Seq_Linha,
        Cod_Empresa,
        Cod_Nucleo
    FROM {config_prod['tabela_destino']}
    WHERE COMPETENCIA = '{competencia}'
    ORDER BY Cod_Rp, Seq_Linha
    """
    
    cursor_prod.execute(query_prod)
    colunas_prod = [desc[0] for desc in cursor_prod.description]
    dados_prod = cursor_prod.fetchall()
    df_prod = pd.DataFrame([tuple(row) for row in dados_prod], columns=colunas_prod)
    
    print(f"\nTotal de registros em PROD: {len(df_prod)}")
    
    if len(df_prod) > 0:
        df_prod['Logradouro_Agencia'] = df_prod['Logradouro_Agencia'].astype(str).str.strip()
        df_prod['Endereco_Agencia'] = df_prod['Endereco_Agencia'].astype(str).str.strip()
        
        print("\nValores únicos em Logradouro_Agencia (PROD):")
        valores_log_prod = df_prod['Logradouro_Agencia'].unique()
        for val in sorted([v for v in valores_log_prod if v and v != 'None']):
            count = (df_prod['Logradouro_Agencia'] == val).sum()
            print(f"  - '{val}': {count} ocorrências")
        
        print("\nValores únicos em Endereco_Agencia (PROD):")
        valores_end_prod = df_prod['Endereco_Agencia'].unique()
        for val in sorted([v for v in valores_end_prod if v and v != 'None']):
            count = (df_prod['Endereco_Agencia'] == val).sum()
            print(f"  - '{val}': {count} ocorrências")
    
    # 4. Comparar e prever resultado
    print("\n" + "="*100)
    print("4. ANÁLISE: O QUE ACONTECERÁ APÓS ADICIONAR MAPEAMENTO")
    print("="*100)
    
    print("\nMapeamento atual:")
    print("  mne_endereco_agencia → Logradouro_Agencia ✅")
    print("  endereco_agencia → (SEM MAPEAMENTO) ❌")
    
    print("\nMapeamento após adicionar:")
    print("  mne_endereco_agencia → Logradouro_Agencia ✅")
    print("  endereco_agencia → Endereco_Agencia ✅")
    
    # Simular o que acontecerá
    print("\n" + "-"*100)
    print("SIMULAÇÃO: DADOS QUE SERÃO INSERIDOS EM HOMOL (após mapeamento)")
    print("-"*100)
    
    # Fazer merge para comparar
    if len(df_bq) > 0 and len(df_homol) > 0:
        # Criar chave de merge
        df_bq['chave'] = df_bq['cod_rp'].astype(str) + '_' + df_bq['seq_linha'].astype(str)
        df_homol['chave'] = df_homol['Cod_Rp'].astype(str) + '_' + df_homol['Seq_Linha'].astype(str)
        df_prod['chave'] = df_prod['Cod_Rp'].astype(str) + '_' + df_prod['Seq_Linha'].astype(str)
        
        # Comparar registros comuns
        chaves_comuns_bq_homol = set(df_bq['chave']) & set(df_homol['chave'])
        chaves_comuns_bq_prod = set(df_bq['chave']) & set(df_prod['chave'])
        
        print(f"\nRegistros comuns BigQuery ↔ HOMOL: {len(chaves_comuns_bq_homol)}")
        print(f"Registros comuns BigQuery ↔ PROD: {len(chaves_comuns_bq_prod)}")
        
        if len(chaves_comuns_bq_homol) > 0:
            print("\nComparando valores para registros comuns:")
            
            # Pegar alguns registros comuns
            chaves_amostra = list(chaves_comuns_bq_homol)[:5]
            
            for chave in chaves_amostra:
                row_bq = df_bq[df_bq['chave'] == chave].iloc[0]
                row_homol = df_homol[df_homol['chave'] == chave].iloc[0]
                
                if chave in df_prod['chave'].values:
                    row_prod = df_prod[df_prod['chave'] == chave].iloc[0]
                else:
                    row_prod = None
                
                print(f"\n  Registro: Cod_Rp={row_bq['cod_rp']}, Seq_Linha={row_bq['seq_linha']}")
                print(f"    BigQuery:")
                print(f"      mne_endereco_agencia: '{row_bq['mne_endereco_agencia']}'")
                print(f"      endereco_agencia: '{row_bq['endereco_agencia']}'")
                print(f"    HOMOL (atual):")
                print(f"      Logradouro_Agencia: '{row_homol['Logradouro_Agencia']}'")
                print(f"      Endereco_Agencia: '{row_homol['Endereco_Agencia']}'")
                if row_prod is not None:
                    print(f"    PROD:")
                    print(f"      Logradouro_Agencia: '{row_prod['Logradouro_Agencia']}'")
                    print(f"      Endereco_Agencia: '{row_prod['Endereco_Agencia']}'")
                
                # Prever o que será inserido após mapeamento
                print(f"    HOMOL (após mapeamento - PREVISÃO):")
                print(f"      Logradouro_Agencia: '{row_bq['mne_endereco_agencia']}' (de mne_endereco_agencia)")
                print(f"      Endereco_Agencia: '{row_bq['endereco_agencia']}' (de endereco_agencia)")
                
                # Verificar se ficará igual a PROD
                if row_prod is not None:
                    igual_log = (row_bq['mne_endereco_agencia'] == row_prod['Logradouro_Agencia'])
                    igual_end = (row_bq['endereco_agencia'] == row_prod['Endereco_Agencia'])
                    
                    if igual_log and igual_end:
                        print(f"      ✅ FICARÁ IGUAL A PROD")
                    else:
                        print(f"      ❌ NÃO ficará igual a PROD")
                        if not igual_log:
                            print(f"        Logradouro_Agencia diferente: BQ='{row_bq['mne_endereco_agencia']}' vs PROD='{row_prod['Logradouro_Agencia']}'")
                        if not igual_end:
                            print(f"        Endereco_Agencia diferente: BQ='{row_bq['endereco_agencia']}' vs PROD='{row_prod['Endereco_Agencia']}'")
    
    # 5. Conclusão
    print("\n" + "="*100)
    print("5. CONCLUSÃO")
    print("="*100)
    
    print("\n⚠️ IMPORTANTE:")
    print("Para que HOMOL fique igual a PROD, é necessário:")
    print("1. Adicionar mapeamento: 'endereco_agencia': 'Endereco_Agencia'")
    print("2. DELETAR os dados atuais de HOMOL para competência 20250801")
    print("3. REINSERIR os dados do BigQuery com o mapeamento correto")
    print("\nSe os dados em PROD também estão incorretos (campos trocados),")
    print("será necessário verificar como PROD foi populado originalmente.")
    
    conn_homol.close()
    conn_prod.close()

if __name__ == "__main__":
    main()









