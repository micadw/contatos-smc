# contatos-smc

Consulta rápida de contatos e organogramas da Secretaria Municipal de Cultura e Economia Criativa (SMC) e dos órgãos do Edifício Matarazzo, da Prefeitura de São Paulo.

**Página:** https://micadw.github.io/contatos-smc/

Tudo vem das páginas oficiais "Lista de Servidores e Contatos" e "Organograma e Estrutura Administrativa", publicadas em Acesso à Informação.

## Como se mantém atualizado

- `data/contatos.json`: os dados exibidos na página.
- `scripts/verificar_fontes.py`: baixa as páginas oficiais e confere se o titular, o e-mail e o telefone de cada registro ainda aparecem nelas. O resultado vai para `data/status.json`, e a página marca cada linha como **ok** ou **revisar**.
- `fontes/`: um retrato em texto de cada página oficial. O diff de cada commit mostra o que a Prefeitura mudou.
- `.github/workflows/verificar.yml`: roda a verificação no dia 1 de cada mês, às 06:00 de São Paulo, ou quando você clica em **Run workflow** (botão "Verificar fontes agora" na página). Se algo precisar de revisão, abre uma issue com o rótulo `verificacao`.

A verificação detecta divergências, mas não reescreve nomes sozinha: um nome novo só entra em `data/contatos.json` depois de conferido.
