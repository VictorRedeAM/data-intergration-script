"""
Mapeamento manual de campos do BigQuery para SQL Server
Este arquivo define mapeamentos explícitos quando os nomes não correspondem automaticamente
"""

# Mapeamento de campos: BigQuery -> SQL Server
MAPEAMENTO_CAMPOS = {
    # Campos com nomes diferentes mas que têm correspondência no SQL Server
    'rede': 'Id_Rede',
    'cd_empresa': 'Cod_Empresa',
    'praca_venda': 'Cod_Praca_Venda',
    'nucleo': 'Cod_Nucleo',
    'mne_vendedor': 'Contato',
    'tip_operacao': 'Tipo_Operacao_Painel1',
    'ref_mapa': 'Referencia_Mapa',
    'exibidora': 'Mne_Exibidora',
    'mercado': 'Mne_Mercado',
    'programa': 'Mne_Programa',
    'programa_aglut': 'Mne_Programa_Aglut',
    'dur_comercial': 'Dur_Material',
    'dt_veiculacao': 'Data_Veiculacao',
    'id_evento': 'Id_Projeto',
    'me_prog_patrc': 'Mne_Programa_Patrocinio',
    'endereco_anunciante': 'Logradouro_Cliente',
    'complemento_ende_cli': 'Complemento_Cliente',
    'cep_anunciante': 'CEP_Cliente',
    'bairro_anunciante': 'Bairro_Cliente',
    'cidade_anunciante': 'Municipio_Cliente',
    'uf_anunciante': 'Estado_Cliente',
    'insc_est_anunciante': 'Inscricao_Estadual_Cliente',
    'insc_munic_anunciante': 'Inscricao_Municipal_Cliente',
    'mne_endereco_agencia': 'Endereco_Agencia',  # CORRIGIDO: para ficar igual a PROD
    'endereco_agencia': 'Logradouro_Agencia',  # ADICIONADO: para ficar igual a PROD
    'complemento_ende_age': 'Complemento_Agencia',
    'cidade_agencia': 'Municipio_Agencia',
    'uf_agencia': 'Estado_Agencia',
    'insc_est_agencia': 'Inscricao_Estadual_Agencia',
    'insc_munic_agencia': 'Inscricao_Municipal_Agencia',
    'atua_no_resultado': 'Atua_Resultado',
    'dh_exclusao': 'Df_Exclusao',
}

# Campos que devem ser ignorados (não inserir no SQL Server)
# Estes campos não têm correspondência na tabela SQL Server
CAMPOS_IGNORAR = [
    'me_empresa',  # Não existe coluna correspondente
    'data_cancelamento',  # Não existe coluna correspondente
    'tipo_fatura',  # Não existe coluna correspondente
    'dt_dado',  # Não existe coluna correspondente
    'pdata',  # Não existe coluna correspondente
]

