"""Catálogo oficial de séries SGS do Banco Central do Brasil (BACEN) e gerador de snapshot local.

Todas as séries listadas abaixo foram auditadas diretamente em https://api.bcb.gov.br/dados/serie/
em 30/12/2026 e representam taxas médias mensais (% a.m.) ou índices oficiais de correção.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BacenSeriesSpec:
    code: int
    key: str
    name_pt: str
    name_en: str
    category: str  # "pf", "pj", "imobiliario", "indice"
    unit: str = "% a.m."
    notes: str = ""


BACEN_SERIES: dict[str, BacenSeriesSpec] = {
    "consignado_inss": BacenSeriesSpec(
        code=25468,
        key="consignado_inss",
        name_pt="Crédito Pessoal Consignado INSS (Aposentados/Pensionistas)",
        name_en="Payroll-Deducted Loan — INSS Retirees (Brazil BCB)",
        category="pf",
        notes="Série oficial de referência para empréstimos consignados do INSS e para recálculo revisional de cartão consignado (RMC/RCC).",
    ),
    "consignado_publico": BacenSeriesSpec(
        code=25467,
        key="consignado_publico",
        name_pt="Crédito Pessoal Consignado — Setor Público",
        name_en="Payroll-Deducted Loan — Public Sector (Brazil BCB)",
        category="pf",
        notes="Servidores públicos federais, estaduais e municipais.",
    ),
    "consignado_privado": BacenSeriesSpec(
        code=25466,
        key="consignado_privado",
        name_pt="Crédito Pessoal Consignado — Setor Privado",
        name_en="Payroll-Deducted Loan — Private Sector (Brazil BCB)",
        category="pf",
    ),
    "consignado_total": BacenSeriesSpec(
        code=25469,
        key="consignado_total",
        name_pt="Crédito Pessoal Consignado — Total",
        name_en="Payroll-Deducted Loan — Total (Brazil BCB)",
        category="pf",
    ),
    "pessoal_nao_consignado": BacenSeriesSpec(
        code=25464,
        key="pessoal_nao_consignado",
        name_pt="Crédito Pessoal Não Consignado",
        name_en="Unsecured Personal Loan (Brazil BCB)",
        category="pf",
    ),
    "veiculos_pf": BacenSeriesSpec(
        code=25471,
        key="veiculos_pf",
        name_pt="Aquisição de Veículos — Pessoa Física (CDC)",
        name_en="Auto Financing — Individuals (Brazil BCB)",
        category="pf",
    ),
    "cheque_especial_pf": BacenSeriesSpec(
        code=25463,
        key="cheque_especial_pf",
        name_pt="Cheque Especial — Pessoa Física",
        name_en="Overdraft Facility — Individuals (Brazil BCB)",
        category="pf",
    ),
    "cartao_rotativo_pf": BacenSeriesSpec(
        code=25477,
        key="cartao_rotativo_pf",
        name_pt="Cartão de Crédito Rotativo — Pessoa Física",
        name_en="Revolving Credit Card — Individuals (Brazil BCB)",
        category="pf",
    ),
    "cartao_parcelado_pf": BacenSeriesSpec(
        code=25478,
        key="cartao_parcelado_pf",
        name_pt="Cartão de Crédito Parcelado — Pessoa Física",
        name_en="Installment Credit Card — Individuals (Brazil BCB)",
        category="pf",
    ),
    "cartao_total_pf": BacenSeriesSpec(
        code=25479,
        key="cartao_total_pf",
        name_pt="Cartão de Crédito Total — Pessoa Física",
        name_en="Total Credit Card — Individuals (Brazil BCB)",
        category="pf",
    ),
    "capital_giro_ate_365": BacenSeriesSpec(
        code=25441,
        key="capital_giro_ate_365",
        name_pt="Capital de Giro PJ — Prazo até 365 dias",
        name_en="Corporate Working Capital <= 365d (Brazil BCB)",
        category="pj",
    ),
    "capital_giro_acima_365": BacenSeriesSpec(
        code=25442,
        key="capital_giro_acima_365",
        name_pt="Capital de Giro PJ — Prazo superior a 365 dias",
        name_en="Corporate Working Capital > 365d (Brazil BCB)",
        category="pj",
    ),
    "capital_giro_total": BacenSeriesSpec(
        code=25444,
        key="capital_giro_total",
        name_pt="Capital de Giro PJ — Total",
        name_en="Corporate Working Capital Total (Brazil BCB)",
        category="pj",
    ),
    "imobiliario_sfh": BacenSeriesSpec(
        code=25498,
        key="imobiliario_sfh",
        name_pt="Financiamento Imobiliário PF — Taxas Reguladas (SFH)",
        name_en="Residential Mortgage — Regulated SFH (Brazil BCB)",
        category="imobiliario",
    ),
    "imobiliario_sfi": BacenSeriesSpec(
        code=25497,
        key="imobiliario_sfi",
        name_pt="Financiamento Imobiliário PF — Taxas de Mercado (SFI)",
        name_en="Residential Mortgage — Market Rate SFI (Brazil BCB)",
        category="imobiliario",
    ),
}


def fetch_sgs_series(code: int, start_ddmmyyyy: str = "01/01/2017", end_ddmmyyyy: str | None = None, timeout: float = 20.0) -> list[dict[str, str]]:
    """Consulta a API oficial pública do Banco Central (SGS)."""
    if end_ddmmyyyy is None:
        end_ddmmyyyy = datetime.now(timezone.utc).strftime("%d/%m/%Y")
    url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"
    params = {"formato": "json", "dataInicial": start_ddmmyyyy, "dataFinal": end_ddmmyyyy}
    with httpx.Client(timeout=timeout, headers={"User-Agent": "VERITAXA/1.0"}) as client:
        r = client.get(url, params=params)
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, list):
            return []
        return data


def lookup_rate_for_month(records: list[dict[str, str]], year_month: str) -> tuple[float, str]:
    """Retorna (taxa_mensal_percentual, mes_referencia_YYYY_MM) mais próximo <= year_month."""
    # Converte records dd/mm/yyyy -> YYYY-MM -> float
    by_ym: dict[str, float] = {}
    for row in records:
        raw_d = str(row.get("data", ""))
        raw_v = str(row.get("valor", ""))
        parts = raw_d.split("/")
        if len(parts) == 3:
            ym = f"{parts[2]}-{parts[1].zfill(2)}"
            try:
                by_ym[ym] = float(raw_v.replace(",", "."))
            except ValueError:
                continue
    if not by_ym:
        raise ValueError("Série BACEN sem registros válidos.")

    if year_month in by_ym:
        return by_ym[year_month], year_month

    sorted_yms = sorted(by_ym.keys())
    # Pega o mês mais recente disponível <= year_month (ou o primeiro disponível se anterior à série)
    earlier = [ym for ym in sorted_yms if ym <= year_month]
    chosen = earlier[-1] if earlier else sorted_yms[0]
    return by_ym[chosen], chosen


def build_bacen_snapshot(output_path: Path, start_ddmmyyyy: str = "01/01/2017") -> dict:
    """Baixa os últimos ~10 anos reais das 15 séries oficiais do BACEN e salva snapshot JSON leve."""
    snapshot = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "Banco Central do Brasil — API Pública SGS (https://api.bcb.gov.br)",
        "series": {},
    }
    for key, spec in BACEN_SERIES.items():
        try:
            rows = fetch_sgs_series(spec.code, start_ddmmyyyy=start_ddmmyyyy)
            compact: dict[str, float] = {}
            for row in rows:
                parts = str(row.get("data", "")).split("/")
                if len(parts) == 3:
                    ym = f"{parts[2]}-{parts[1].zfill(2)}"
                    try:
                        compact[ym] = round(float(str(row["valor"]).replace(",", ".")), 4)
                    except ValueError:
                        continue
            snapshot["series"][key] = {
                **asdict(spec),
                "values": compact,
            }
            logger.info("BACEN SGS %d (%s): %d meses carregados.", spec.code, key, len(compact))
        except Exception as exc:
            logger.warning("Falha ao baixar série %d (%s): %s", spec.code, key, exc)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return snapshot
