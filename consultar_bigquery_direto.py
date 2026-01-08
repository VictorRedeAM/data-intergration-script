"""
Script para consultar BigQuery DIRETAMENTE e mostrar os dados
exatamente como vêm, SEM processamento do pandas
"""

from google.cloud import bigquery
import config

# ============================
# CONFIGURAÇÕES
# ============================
COMPETENCIA = "20250801"
LIMITE_LINHAS = 10

print("="*100)
print("CONSULTANDO BIGQUERY DIRETAMENTE (SEM PROCESSAMENTO)")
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

print("\nQuery executada:")
print(query)
print("\n" + "="*100)
print("RESULTADO DIRETO DO BIGQUERY (SEM PROCESSAMENTO):")
print("="*100 + "\n")

# Executar query e obter resultados DIRETOS (sem DataFrame)
query_job = client.query(query)
results = query_job.result()

# Mostrar resultados EXATAMENTE como vêm do BigQuery
linha_num = 0
for row in results:
    linha_num += 1
    print(f"\n{'='*100}")
    print(f"LINHA {linha_num}:")
    print(f"{'='*100}")
    
    # Mostrar cada campo EXATAMENTE como vem
    for campo, valor in row.items():
        tipo_valor = type(valor).__name__
        print(f"  Campo: {campo}")
        print(f"    Valor: {repr(valor)}")
        print(f"    Tipo Python: {tipo_valor}")
        print(f"    Valor (str): {str(valor)}")
        print()

print("\n" + "="*100)
print("RESUMO:")
print("="*100)
print(f"Total de linhas retornadas: {linha_num}")
print("\nOs dados acima são EXATAMENTE como vêm do BigQuery, sem nenhum processamento.")
print("Cada campo é retornado separadamente, não em formato concatenado.")










