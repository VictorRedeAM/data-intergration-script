"""
Script para mostrar dados do BigQuery 100% BRUTOS
SEM NENHUMA formatação, exatamente como vêm
"""

from google.cloud import bigquery
import config

# ============================
# CONFIGURAÇÕES
# ============================
COMPETENCIA = "20250801"
LIMITE_LINHAS = 10

print("="*100)
print("DADOS 100% BRUTOS DO BIGQUERY - SEM NENHUMA FORMATAÇÃO")
print("="*100)

# Conectar ao BigQuery
client = bigquery.Client.from_service_account_json(config.GCP_KEY_PATH)

ano = COMPETENCIA[:4]
mes = COMPETENCIA[4:6]
dia = COMPETENCIA[6:8]
data_formatada = f"{ano}-{mes}-{dia}"

query = f"""
SELECT *
FROM `{config.PROJECT_ID}.{config.DATASET}.{config.TABELA}`
WHERE (
    COMPETENCIA = DATE('{data_formatada}')
    OR CAST(COMPETENCIA AS STRING) = '{COMPETENCIA}'
    OR CAST(COMPETENCIA AS STRING) = '{data_formatada}'
)
AND nucleo IS NOT NULL
ORDER BY competencia, cd_empresa, nucleo
LIMIT {LIMITE_LINHAS}
"""

# Executar query e obter resultados DIRETOS
query_job = client.query(query)
results = query_job.result()

print("\nDADOS BRUTOS (sem formatação de tabela):\n")

# Mostrar dados COMPLETAMENTE BRUTOS
linha_num = 0
for row in results:
    linha_num += 1
    print(f"\n{'='*100}")
    print(f"LINHA {linha_num}:")
    print(f"{'='*100}")
    
    # Mostrar cada campo EXATAMENTE como vem (sem formatação)
    for campo, valor in row.items():
        # Mostrar tipo e valor exato
        tipo_python = type(valor).__name__
        
        # Para strings, usar repr() para mostrar espaços exatos
        if isinstance(valor, str):
            print(f"{campo}: {repr(valor)} (tipo: {tipo_python})")
        else:
            print(f"{campo}: {valor} (tipo: {tipo_python})")

print("\n" + "="*100)
print(f"Total de linhas: {linha_num}")
print("="*100)
print("\nIMPORTANTE:")
print("- Valores são EXATAMENTE como vêm do BigQuery")
print("- Strings são mostradas com repr() para preservar espaços em branco")
print("- Tipos Python são mostrados para cada campo")
print("- NENHUMA formatação de tabela foi aplicada")










