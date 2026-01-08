# BigQuery para SQL Server - Carga de Dados

Script para carregar dados do Google BigQuery para SQL Server com controle de metadados.

## 📋 Funcionalidades

- Carga incremental de dados do BigQuery para SQL Server
- Controle de metadados com hash para verificação de integridade
- Logs detalhados de execução
- Suporte a múltiplos ambientes SQL Server

## 🚀 Instalação

```bash
pip install pandas google-cloud-bigquery pyodbc
```

## ⚙️ Configuração

Edite o arquivo `config.py`:

- **BigQuery**: Configure credenciais, projeto, dataset e tabela
- **SQL Server**: Escolha o ambiente (SISOPEC ou padrão) alterando `USE_SISOPEC`
- **Competência**: Defina o filtro de mês (`COMPETENCIA_FILTRO`)

## 🔧 Execução

### Carga de Dados
```bash
python bq2sql_full_load.py
```

### Análise de Dados
```bash
# Analisar competência específica
python analisar_dados.py 20250801

# Analisar competência do config.py
python analisar_dados.py
```

## 📁 Estrutura

```
├── bq2sql_full_load.py    # Script principal de carga
├── analisar_dados.py      # Script unificado de análise
├── config.py              # Configurações
├── mapeamento_campos.py   # Mapeamento de campos
├── README.md              # Este arquivo
└── logs/                  # Logs de execução
```

## 📊 Monitoramento

- **Logs**: Pasta `logs/` com arquivos por execução
- **Tabela de controle**: `metadata_controle_importacao` no SQL Server
- **Análise**: Use `analisar_dados.py` para comparar BigQuery vs SQL Server

## 📈 Análise de Dados

O script `analisar_dados.py` fornece:
- Comparação de quantidade de registros (BigQuery vs SQL Server)
- Análise de campos NULL/vazios
- Estatísticas financeiras (total, média, min, max)
- Distribuições por Rede, Empresa, Programa e Mercado
- Amostra de dados e qualidade dos dados

## 🔒 Segurança

- Credenciais armazenadas em arquivo separado
- Não versionar arquivos de credenciais
