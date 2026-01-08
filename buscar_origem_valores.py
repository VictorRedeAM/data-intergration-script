"""
Buscar origem dos valores específicos que aparecem em HOMOL e PROD
"""

from google.cloud import bigquery
import config
import pandas as pd

def main():
    print("="*100)
    print("BUSCANDO ORIGEM DOS VALORES ESPECÍFICOS")
    print("="*100)
    
    client = bigquery.Client.from_service_account_json(config.GCP_KEY_PATH)
    competencia = config.COMPETENCIA_FILTRO
    
    ano = competencia[:4]
    mes = competencia[4:6]
    dia = competencia[6:8]
    data_formatada = f"{ano}-{mes}-{dia}"
    
    # Valores que aparecem nos servidores
    valores_buscar = {
        'HOMOL_Logradouro': ['MAN1', 'API1'],
        'HOMOL_Endereco': ['RIO', 'RUA'],
        'PROD_Logradouro': ['RIO MADEIRA', 'TRIANGULO MINEIRO'],
        'PROD_Endereco': ['MAN1', 'JIP1']
    }
    
    # Consultar todos os campos de texto da tabela
    query = f"""
    SELECT *
    FROM `{config.PROJECT_ID}.{config.DATASET}.{config.TABELA}`
    WHERE (
        COMPETENCIA = DATE('{data_formatada}')
        OR CAST(COMPETENCIA AS STRING) = '{competencia}'
    )
    AND nucleo IS NOT NULL
    LIMIT 200
    """
    
    print("\nConsultando BigQuery para encontrar origem dos valores...")
    df = client.query(query).to_dataframe()
    
    print(f"\nTotal de registros consultados: {len(df)}")
    print(f"Total de colunas: {len(df.columns)}")
    
    # Buscar cada valor em todas as colunas
    print("\n" + "="*100)
    print("BUSCANDO VALORES DE HOMOL - Logradouro_Agencia")
    print("="*100)
    
    for valor in valores_buscar['HOMOL_Logradouro']:
        print(f"\n🔍 Buscando: '{valor}'")
        encontrado = False
        for col in df.columns:
            if df[col].dtype == 'object':  # Colunas de string
                valores_col = df[col].astype(str).str.strip()
                if valor in valores_col.values:
                    count = (valores_col == valor).sum()
                    print(f"  ✅ ENCONTRADO em '{col}': {count} ocorrências")
                    encontrado = True
                    # Mostrar exemplo
                    exemplo = df[df[col].astype(str).str.strip() == valor].iloc[0]
                    print(f"     Exemplo: COMPETENCIA={exemplo.get('COMPETENCIA')}, cod_rp={exemplo.get('cod_rp')}")
        if not encontrado:
            print(f"  ❌ NÃO encontrado em nenhuma coluna")
    
    print("\n" + "="*100)
    print("BUSCANDO VALORES DE HOMOL - Endereco_Agencia")
    print("="*100)
    
    for valor in valores_buscar['HOMOL_Endereco']:
        print(f"\n🔍 Buscando: '{valor}'")
        encontrado = False
        for col in df.columns:
            if df[col].dtype == 'object':
                valores_col = df[col].astype(str).str.strip()
                if valor in valores_col.values:
                    count = (valores_col == valor).sum()
                    print(f"  ✅ ENCONTRADO em '{col}': {count} ocorrências")
                    encontrado = True
        if not encontrado:
            print(f"  ❌ NÃO encontrado em nenhuma coluna")
    
    print("\n" + "="*100)
    print("BUSCANDO VALORES DE PROD - Logradouro_Agencia")
    print("="*100)
    
    for valor in valores_buscar['PROD_Logradouro']:
        print(f"\n🔍 Buscando: '{valor}'")
        encontrado = False
        for col in df.columns:
            if df[col].dtype == 'object':
                valores_col = df[col].astype(str).str.strip()
                if valor in valores_col.values:
                    count = (valores_col == valor).sum()
                    print(f"  ✅ ENCONTRADO em '{col}': {count} ocorrências")
                    encontrado = True
        if not encontrado:
            print(f"  ❌ NÃO encontrado em nenhuma coluna")
            # Buscar parcial
            for col in df.columns:
                if df[col].dtype == 'object':
                    valores_col = df[col].astype(str).str.strip()
                    if valor.upper() in valores_col.str.upper().values:
                        print(f"  ⚠️ Encontrado parcialmente em '{col}' (case-insensitive)")
    
    print("\n" + "="*100)
    print("BUSCANDO VALORES DE PROD - Endereco_Agencia")
    print("="*100)
    
    for valor in valores_buscar['PROD_Endereco']:
        print(f"\n🔍 Buscando: '{valor}'")
        encontrado = False
        for col in df.columns:
            if df[col].dtype == 'object':
                valores_col = df[col].astype(str).str.strip()
                if valor in valores_col.values:
                    count = (valores_col == valor).sum()
                    print(f"  ✅ ENCONTRADO em '{col}': {count} ocorrências")
                    encontrado = True
        if not encontrado:
            print(f"  ❌ NÃO encontrado em nenhuma coluna")
    
    # Mostrar todos os valores únicos de campos relacionados
    print("\n" + "="*100)
    print("VALORES ÚNICOS EM CAMPOS RELACIONADOS")
    print("="*100)
    
    campos_relacionados = ['mercado', 'exibidora', 'praca_venda', 'mne_agencia', 
                          'mne_endereco_agencia', 'endereco_agencia', 'endereco_anunciante']
    
    for campo in campos_relacionados:
        if campo in df.columns:
            valores = df[campo].dropna().astype(str).str.strip().unique()[:20]
            print(f"\n{campo}:")
            for val in valores:
                if val and val != '':
                    print(f"  - '{val}'")

if __name__ == "__main__":
    main()









