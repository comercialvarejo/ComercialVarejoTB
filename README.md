# Painel de Vendedores · Canção / GTF

Painel de acompanhamento de vendas, metas e campanha por vendedor (2026).

## O que tem aqui

|Arquivo|Para que serve|
|-|-|
|`acompanhamento-vendedores.html`|O painel. Abrir no navegador (computador ou celular). Cada login só vê os próprios dados (criptografados).|
|`\_sistema/build\_painel.py`|Gera o painel a partir da ACUM e das planilhas da pasta.|
|`\_sistema/extras\_painel.py`|Funções extras do build (ranking, fechamento do mês, rentabilidade etc.).|
|`\_sistema/painel\_template.html`|Layout do painel.|

## O que NÃO vai para o GitHub (fica na pasta Acum do OneDrive)

A ACUM (`VendaAcum\*.csv`), `Usuarios\_Painel.xlsx`, `Senhas\_Painel.xlsx`, `Campanha\_2026.xlsx`,
`Metas\_Vigentes\_2026.xlsx`, a pasta `Metas` e a pasta `Fechamentos`.
Esses arquivos têm senhas e dados de venda/metas. O `.gitignore` já bloqueia todos eles.

## Como atualizar

1. Gerar o painel com os dados da pasta Acum:

```
   python \_sistema/build\_painel.py --acum "<pasta Acum>/VendaAcum\_2025 (2).csv" --pasta "<pasta Acum>/Painel" --template \_sistema/painel\_template.html --saida index.html
   ```

   (precisa de Python com `pandas`, `openpyxl` e `cryptography`)

2. Subir o `index.html` novo para o GitHub (commit + push).

Obs.: a atualização automática diária grava o painel na pasta Acum\\Painel do OneDrive.
Para o GitHub ficar igual, o `index.html` precisa ser enviado de novo depois de cada atualização.

