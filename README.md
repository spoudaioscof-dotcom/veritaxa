# VERITAXA — Micro-SaaS Self-Service de Perícia Bancária & Auditoria de Juros (BR + EN)

Ferramenta tecnológica **100% automatizada (zero interação humana)** e **custo zero de hospedagem (R$ 0/mês)** para auditoria matemática de contratos bancários com a **Taxa Média Oficial do Banco Central do Brasil (API SGS ao vivo)**.

## O Que o Sistema Faz (Paridade Python + Web Client-Side)
1. **Auditoria de Contratos Bancários & Taxa Efetiva Real (TIR):**
   - Consulta automaticamente em tempo real as **15 séries oficiais SGS do Banco Central** (`25468` Consignado INSS, `25467` Público, `25466` Privado, `25464` Pessoal, `25471` Veículos CDC, `25441`/`25442`/`25444` Capital de Giro PJ, `25498`/`25497` Imobiliário SFH/SFI, `25463` Cheque Especial, `25477`/`25478`/`25479` Cartão) com fallback automático para snapshot auditado de 10 anos;
   - Apura a **TIR real sobre o valor líquido liberado** (expondo juros ocultos de seguros prestamista e tarifas embutidas);
   - Recalcula parcela a parcela em **3 metodologias**: **Tabela Price (BACEN)**, **Sistema SAC (BACEN)** e **Método de Gauss / MAJS (Juros Simples)**;
   - Calcula economia total, restituição simples e em dobro (art. 42 CDC) + gráfico SVG comparativo.
2. **Simulador Pericial RMC / RCC:** converte cartão de crédito consignado (desconto contínuo) em empréstimo consignado tradicional à Série `25468`.
3. **Auditoria Forense — Lei de Benford (1º Dígito):** teste de Nigrini (MAD e Qui-Quadrado) para triagem de extratos e faturas.
4. **Exportação Instantânea Self-Service:**
   - **Planilha Excel com fórmulas abertas** (3 abas: Resumo Pericial, Evolução Price BACEN e Evolução Gauss/MAJS);
   - **Memória de Cálculo Técnica em PDF** (impressão limpa via `@media print`);
   - Motor Python (`engine/excel_report.py`) gera `.xlsx` nativo via `openpyxl` com fórmulas abertas para laudos em lote, pesquisa **ANPEC-FEBRABAN (R$ 15 mil)** e dossiê **FAPDF 2027 (R$ 53k–200k)**.

## Arquitetura de SEO Orgânico Custo Zero (7 Páginas Dedicadas + Sitemap + JSON-LD)
- `/` — Hub Principal (Perícia Bancária & Taxa Média BACEN)
- `/consignado/` — Calculadora de Juros Abusivos em Empréstimo Consignado
- `/rmc-rcc/` — Simulador de Revisão RMC e RCC
- `/veiculos-cdc/` — Calculadora Revisional de Financiamento de Veículos (CDC)
- `/capital-de-giro/` — Auditoria de Capital de Giro Empresarial (PJ)
- `/imobiliario/` — Perícia de Financiamento Imobiliário SFH / SFI
- `/en/` — Versão Global em Inglês (*VERITAXA Forensic Loan & APR Auditor*)

## Como Publicar a Custo R$ 0 e Ligar a Monetização Self-Service (Pix / Cartão)
1. **Hospedagem Gratuita (R$ 0/mês):**
   - Suba este repositório no GitHub e ative **Settings → Pages → Source: GitHub Actions** (o workflow `.github/workflows/deploy_pages.yml` publica o site e atualiza automaticamente o snapshot do BACEN todo dia 5 de cada mês!).
   - *Alternativa ainda mais rápida:* conecte o repositório no **Cloudflare Pages** (diretório de build: `web`, custo R$ 0/mês, HTTPS e CDN global).
2. **Indexação Orgânica no Google (R$ 0):**
   - Cadastre a URL publicada no **Google Search Console** e envie `sitemap.xml`.
3. **Ativar Cobrança Automática Pix / Cartão (Zero Contato Humano):**
   - Crie 1 produto digital na **Kiwify / Asaas / Mercado Pago / Stripe** (ex.: *Acesso Pro VERITAXA — R$ 49 avulso ou R$ 147/mês*) configurando a URL de redirecionamento pós-pagamento para `https://SEU-SITE/?pro=VERITAXA2027`.
   - Em `web/assets/app.js`, altere `VERITAXA_PAYWALL.enabled = true` e preencha `checkoutUrl` com o link do seu checkout.

## Comandos Locais
```powershell
# Reconstruir snapshot oficial do BACEN (10 anos reais) e gerar todas as 7 páginas SEO
.\.venv\Scripts\python.exe -m engine.build_site

# Rodar todos os testes automatizados (matemática, Excel com fórmulas e SEO)
.\.venv\Scripts\python.exe -m pytest -v

# Abrir pré-visualização local no navegador
.\.venv\Scripts\python.exe serve_veritaxa.py
```
