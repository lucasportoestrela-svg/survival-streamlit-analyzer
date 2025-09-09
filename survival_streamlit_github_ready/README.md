# Survival Crypto Analyzer — GitHub-ready (Streamlit)

Este repositório é um app Streamlit pronto para deploy que analisa **todos os pares USDT perp** na **Binance Futures** (APIs públicas) e gera sinais técnicos (EMA, RSI, MACD), Fibonacci e pivôs S/R.

## Como usar (deploy rápido no Streamlit Cloud)

1. Crie um **repositório novo no GitHub** e envie os arquivos deste pacote (`app.py`, `requirements.txt`, `.streamlit/config.toml`).
2. Acesse https://streamlit.io/cloud e conecte sua conta do GitHub.
3. Clique em **New app** → selecione o repositório e o `app.py` → Deploy.
4. Em poucos minutos o Streamlit Cloud irá gerar o link público do seu app.

## Observações
- Usa endpoints públicos da Binance Futures (`https://fapi.binance.com`). Sem necessidade de API key para leitura.
- Respeite limites de taxa. Ajuste o slider "Máx. pares" para não sobrecarregar.
- O app **não executa ordens** — é só um analisador técnico.
- Se quiser alertas (Telegram/Discord) ou salvar sinais automaticamente (Google Sheets), posso adicionar na próxima versão.