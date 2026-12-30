"""Motor Matemático-Pericial Bancário do VERITAXA.

Implementa com rigor de perícia judicial econômico-financeira:
- Apuração da TIR Real / Taxa Efetiva Mensal e Anual (Newton-Raphson + Bissecção)
- Detecção de juros ocultos, taxas acima da média BACEN (STJ REsp 1.061.530/RS) e tarifas/seguros embutidos
- Recálculo completo em 3 metodologias:
  1) Tabela Price (Juros Compostos) na Taxa Média Oficial do BACEN
  2) Sistema SAC (Amortização Constante) na Taxa Média Oficial do BACEN
  3) Método de Gauss / MAJS (Juros Simples / Linear) — referência pericial para afastamento de anatocismo
- Modo específico RMC / RCC (Cartão de Crédito Consignado convertido em Empréstimo Consignado Tradicional)
- Auditoria Forense Estatística via Lei de Benford (1º dígito) para extratos e lançamentos
"""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field

AmortizationSystem = Literal["price", "sac", "gauss"]


class ContractInput(BaseModel):
    """Parâmetros de entrada de um contrato bancário para auditoria pericial."""

    contract_label: str = "Contrato Bancário"
    modality_key: str = "consignado_inss"
    contract_date: str = "2024-06"  # YYYY-MM
    principal_contracted: float = Field(..., gt=0, description="Valor financiado nominal constante do contrato (R$)")
    embedded_fees: float = Field(0.0, ge=0, description="Tarifas/seguros embutidos indevidos (seguro prestamista, TAC, registro, etc.)")
    installment_value: float = Field(..., gt=0, description="Valor da parcela mensal efetivamente cobrada (R$)")
    total_installments: int = Field(..., ge=1, le=600, description="Prazo total em meses (n)")
    paid_installments: int = Field(0, ge=0, description="Quantidade de parcelas já pagas até a data-base")
    contract_rate_monthly_pct: float | None = Field(None, ge=0, description="Taxa mensal declarada no contrato (% a.m.)")
    bacen_rate_monthly_pct: float = Field(..., gt=0, description="Taxa média oficial de mercado BACEN na data (% a.m.)")
    original_system: Literal["price", "sac"] = "price"


class ScheduleRow(BaseModel):
    n: int
    pmt_original: float
    interest_original: float
    amort_original: float
    balance_original: float
    pmt_recalc: float
    interest_recalc: float
    amort_recalc: float
    balance_recalc: float
    monthly_overcharge: float
    cumulative_overcharge: float


class ScenarioResult(BaseModel):
    name: str
    system: AmortizationSystem
    annual_rate_pct: float
    monthly_rate_pct: float
    principal_used: float
    first_installment: float
    last_installment: float
    total_paid_contract: float
    total_recalculated: float
    total_savings: float
    overcharge_paid_simple: float
    overcharge_paid_double: float
    remaining_balance_original: float
    remaining_balance_recalc: float
    schedule: list[ScheduleRow] = Field(default_factory=list)


class AuditReport(BaseModel):
    contract_label: str
    modality_key: str
    contract_date: str
    net_principal_released: float
    embedded_fees: float
    implied_monthly_rate_on_contracted_pct: float
    implied_monthly_rate_on_net_pct: float
    implied_annual_rate_on_net_pct: float
    contract_declared_monthly_pct: float | None
    rate_discrepancy_pp: float | None
    bacen_monthly_pct: float
    bacen_annual_pct: float
    bacen_ratio: float
    excess_over_bacen_pct: float
    abusiveness_tier: Literal["CONFORME", "ATENCAO", "INDICIO_MODERADO", "INDICIO_FORTE"]
    abusiveness_label: str
    scenario_bacen_price: ScenarioResult
    scenario_bacen_sac: ScenarioResult
    scenario_gauss_bacen: ScenarioResult


def monthly_to_annual_pct(monthly_pct: float) -> float:
    r = monthly_pct / 100.0
    return ((1.0 + r) ** 12 - 1.0) * 100.0


def pmt_price(principal: float, monthly_rate: float, n: int) -> float:
    if n <= 0:
        raise ValueError("n must be > 0")
    if monthly_rate <= 1e-12:
        return principal / n
    factor = (1.0 + monthly_rate) ** n
    return principal * (monthly_rate * factor) / (factor - 1.0)


def solve_implied_monthly_rate(principal: float, installment: float, n: int) -> float:
    """Resolve a TIR mensal exata (em decimal, ex: 0.025 = 2,5% a.m.) para uma série uniforme de n parcelas."""
    if principal <= 0 or installment <= 0 or n <= 0:
        raise ValueError("Principal, installment, and n must be positive.")
    total_paid = installment * n
    if total_paid <= principal * (1.0 + 1e-12):
        return 0.0

    def f(r: float) -> float:
        return pmt_price(principal, r, n) - installment

    lo, hi = 1e-9, 1.0  # até 100% ao mês
    while f(hi) < 0 and hi < 10.0:
        hi *= 2.0

    for _ in range(120):
        mid = 0.5 * (lo + hi)
        val = f(mid)
        if abs(val) < 1e-10 or (hi - lo) < 1e-12:
            return mid
        if val < 0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def build_price_schedule(principal: float, monthly_rate: float, n: int) -> list[tuple[float, float, float, float]]:
    """Retorna lista de (pmt, juros, amortizacao, saldo_devedor) para n meses na Tabela Price."""
    pmt = pmt_price(principal, monthly_rate, n)
    bal = principal
    rows: list[tuple[float, float, float, float]] = []
    for k in range(1, n + 1):
        interest = bal * monthly_rate
        amort = pmt - interest
        if k == n:
            amort = bal
            pmt_k = amort + interest
            bal = 0.0
        else:
            pmt_k = pmt
            bal = max(0.0, bal - amort)
        rows.append((pmt_k, interest, amort, bal))
    return rows


def build_sac_schedule(principal: float, monthly_rate: float, n: int) -> list[tuple[float, float, float, float]]:
    """Retorna lista de (pmt, juros, amortizacao, saldo_devedor) no Sistema SAC."""
    amort = principal / n
    bal = principal
    rows: list[tuple[float, float, float, float]] = []
    for k in range(1, n + 1):
        interest = bal * monthly_rate
        if k == n:
            amort_k = bal
            bal = 0.0
        else:
            amort_k = amort
            bal = max(0.0, bal - amort_k)
        pmt_k = amort_k + interest
        rows.append((pmt_k, interest, amort_k, bal))
    return rows


def build_gauss_schedule(principal: float, monthly_rate: float, n: int) -> list[tuple[float, float, float, float]]:
    """Método de Gauss / MAJS (Amortização a Juros Simples — sem capitalização composta).

    Fórmula clássica pericial:
        PMT = P * (1 + i * n) / [ n + i * n * (n - 1) / 2 ]
        IP = (2 * P * i) / [ n * (2 + i * (n - 1)) ]  (índice de ponderação dos juros)
        J_k = IP * (n - k + 1) * (soma ajustada) -> garantindo soma(Amort) == P e soma(J_k) == n*PMT - P.
    """
    if monthly_rate <= 1e-12:
        return build_sac_schedule(principal, 0.0, n)

    denom = n + monthly_rate * (n * (n - 1) / 2.0)
    pmt = principal * (1.0 + monthly_rate * n) / denom
    total_interest = max(0.0, pmt * n - principal)
    weight_sum = n * (n + 1) / 2.0

    bal = principal
    rows: list[tuple[float, float, float, float]] = []
    for k in range(1, n + 1):
        weight = n - k + 1
        interest = total_interest * (weight / weight_sum)
        if k == n:
            amort = bal
            pmt_k = amort + interest
            bal = 0.0
        else:
            amort = pmt - interest
            pmt_k = pmt
            bal = max(0.0, bal - amort)
        rows.append((pmt_k, interest, amort, bal))
    return rows


def _compare_scenario(
    name: str,
    system: AmortizationSystem,
    orig_rows: list[tuple[float, float, float, float]],
    recalc_rows: list[tuple[float, float, float, float]],
    monthly_rate_pct: float,
    principal_used: float,
    paid_installments: int,
) -> ScenarioResult:
    n = len(orig_rows)
    paid_n = min(max(0, paid_installments), n)

    schedule: list[ScheduleRow] = []
    cum_over = 0.0
    over_paid = 0.0

    for idx in range(n):
        pmt_o, int_o, amo_o, bal_o = orig_rows[idx]
        pmt_r, int_r, amo_r, bal_r = recalc_rows[idx]
        diff = pmt_o - pmt_r
        cum_over += diff
        if idx < paid_n:
            over_paid += diff
        schedule.append(
            ScheduleRow(
                n=idx + 1,
                pmt_original=round(pmt_o, 2),
                interest_original=round(int_o, 2),
                amort_original=round(amo_o, 2),
                balance_original=round(bal_o, 2),
                pmt_recalc=round(pmt_r, 2),
                interest_recalc=round(int_r, 2),
                amort_recalc=round(amo_r, 2),
                balance_recalc=round(bal_r, 2),
                monthly_overcharge=round(diff, 2),
                cumulative_overcharge=round(cum_over, 2),
            )
        )

    total_orig = sum(r[0] for r in orig_rows)
    total_recalc = sum(r[0] for r in recalc_rows)
    rem_orig = orig_rows[paid_n - 1][3] if paid_n > 0 else orig_rows[0][3] + orig_rows[0][2]
    rem_recalc = recalc_rows[paid_n - 1][3] if paid_n > 0 else principal_used

    over_simple = round(max(0.0, over_paid), 2)
    return ScenarioResult(
        name=name,
        system=system,
        monthly_rate_pct=round(monthly_rate_pct, 4),
        annual_rate_pct=round(monthly_to_annual_pct(monthly_rate_pct), 2),
        principal_used=round(principal_used, 2),
        first_installment=round(recalc_rows[0][0], 2),
        last_installment=round(recalc_rows[-1][0], 2),
        total_paid_contract=round(total_orig, 2),
        total_recalculated=round(total_recalc, 2),
        total_savings=round(total_orig - total_recalc, 2),
        overcharge_paid_simple=over_simple,
        overcharge_paid_double=round(over_simple * 2.0, 2),
        remaining_balance_original=round(rem_orig, 2),
        remaining_balance_recalc=round(rem_recalc, 2),
        schedule=schedule,
    )


def run_contract_audit(inp: ContractInput) -> AuditReport:
    """Executa auditoria pericial completa de um contrato bancário."""
    net_principal = max(1.0, inp.principal_contracted - inp.embedded_fees)
    n = inp.total_installments

    rate_on_contracted = solve_implied_monthly_rate(inp.principal_contracted, inp.installment_value, n)
    rate_on_net = solve_implied_monthly_rate(net_principal, inp.installment_value, n)

    rate_contracted_pct = rate_on_contracted * 100.0
    rate_net_pct = rate_on_net * 100.0
    rate_net_annual_pct = monthly_to_annual_pct(rate_net_pct)

    bacen_m = inp.bacen_rate_monthly_pct / 100.0
    bacen_annual_pct = monthly_to_annual_pct(inp.bacen_rate_monthly_pct)

    # Relação entre taxa efetiva praticada (sobre valor líquido liberado) e taxa média BACEN
    ratio = rate_net_pct / inp.bacen_rate_monthly_pct if inp.bacen_rate_monthly_pct > 0 else 1.0
    excess_pct = (ratio - 1.0) * 100.0

    # Critério técnico-jurisprudencial referencial (STJ REsp 1.061.530/RS — avaliação de discrepância)
    if ratio >= 1.50:
        tier = "INDICIO_FORTE"
        label = "Indício Forte de Abusividade (>= 50% acima da Taxa Média BACEN)"
    elif ratio >= 1.25:
        tier = "INDICIO_MODERADO"
        label = "Indício Moderado de Sobrepreço (25% a 50% acima da Média BACEN)"
    elif ratio > 1.05 or inp.embedded_fees > 0:
        tier = "ATENCAO"
        label = "Atenção Técnica (Acima da Média BACEN ou com Tarifas/Seguros Embutidos)"
    else:
        tier = "CONFORME"
        label = "Dentro da Faixa Média de Mercado BACEN"

    discrepancy_pp = (
        round(rate_net_pct - inp.contract_rate_monthly_pct, 4)
        if inp.contract_rate_monthly_pct is not None
        else None
    )

    # Fluxo original cobrado pelo banco
    orig_rows = build_price_schedule(inp.principal_contracted, rate_on_contracted, n)

    # Cenários recalculados (expurgando tarifas indevidas + aplicando Taxa Média BACEN)
    recalc_rate = min(rate_on_net, bacen_m)
    recalc_rate_pct = recalc_rate * 100.0

    price_rows = build_price_schedule(net_principal, recalc_rate, n)
    sac_rows = build_sac_schedule(net_principal, recalc_rate, n)
    gauss_rows = build_gauss_schedule(net_principal, recalc_rate, n)

    sc_price = _compare_scenario(
        "Recálculo Taxa Média BACEN (Price)",
        "price",
        orig_rows,
        price_rows,
        recalc_rate_pct,
        net_principal,
        inp.paid_installments,
    )
    sc_sac = _compare_scenario(
        "Recálculo Taxa Média BACEN (SAC)",
        "sac",
        orig_rows,
        sac_rows,
        recalc_rate_pct,
        net_principal,
        inp.paid_installments,
    )
    sc_gauss = _compare_scenario(
        "Método de Gauss / MAJS (Juros Simples + BACEN)",
        "gauss",
        orig_rows,
        gauss_rows,
        recalc_rate_pct,
        net_principal,
        inp.paid_installments,
    )

    return AuditReport(
        contract_label=inp.contract_label,
        modality_key=inp.modality_key,
        contract_date=inp.contract_date,
        net_principal_released=round(net_principal, 2),
        embedded_fees=round(inp.embedded_fees, 2),
        implied_monthly_rate_on_contracted_pct=round(rate_contracted_pct, 4),
        implied_monthly_rate_on_net_pct=round(rate_net_pct, 4),
        implied_annual_rate_on_net_pct=round(rate_net_annual_pct, 2),
        contract_declared_monthly_pct=inp.contract_rate_monthly_pct,
        rate_discrepancy_pp=discrepancy_pp,
        bacen_monthly_pct=round(inp.bacen_rate_monthly_pct, 4),
        bacen_annual_pct=round(bacen_annual_pct, 2),
        bacen_ratio=round(ratio, 4),
        excess_over_bacen_pct=round(excess_pct, 2),
        abusiveness_tier=tier,
        abusiveness_label=label,
        scenario_bacen_price=sc_price,
        scenario_bacen_sac=sc_sac,
        scenario_gauss_bacen=sc_gauss,
    )


def simulate_rmc_rcc_conversion(
    amount_withdrawn: float,
    monthly_rmc_deduction: float,
    months_already_deducted: int,
    bacen_consignado_monthly_pct: float,
    target_term_months: int = 84,
) -> dict[str, float]:
    """Simula a conversão judicial de RMC/RCC (desconto perpétuo no benefício) em Empréstimo Consignado Tradicional."""
    if amount_withdrawn <= 0 or monthly_rmc_deduction <= 0 or months_already_deducted < 0:
        raise ValueError("Parâmetros inválidos para simulação RMC/RCC.")

    r = bacen_consignado_monthly_pct / 100.0
    fair_pmt = pmt_price(amount_withdrawn, r, target_term_months)
    fair_total_contract = fair_pmt * target_term_months
    total_deducted_so_far = monthly_rmc_deduction * months_already_deducted

    # Quanto deveria ter sido pago até o mês atual no consignado tradicional
    months_due = min(months_already_deducted, target_term_months)
    fair_paid_so_far = fair_pmt * months_due
    excess_paid_simple = max(0.0, total_deducted_so_far - fair_paid_so_far)

    # Saldo remanescente justo caso ainda não quitado pelo total já descontado
    schedule = build_price_schedule(amount_withdrawn, r, target_term_months)
    if months_already_deducted >= target_term_months:
        fair_remaining_balance = 0.0
    elif months_already_deducted == 0:
        fair_remaining_balance = amount_withdrawn
    else:
        fair_remaining_balance = schedule[months_already_deducted - 1][3]

    # Indébito líquido considerando quitação integral pelo valor já descontado
    net_overpayment_vs_full_contract = max(0.0, total_deducted_so_far - fair_total_contract)

    excess_simple = round(max(0.0, total_deducted_so_far - fair_paid_so_far), 2)
    return {
        "amount_withdrawn": round(amount_withdrawn, 2),
        "monthly_rmc_deduction": round(monthly_rmc_deduction, 2),
        "months_already_deducted": months_already_deducted,
        "total_deducted_so_far": round(total_deducted_so_far, 2),
        "fair_consignado_monthly_pmt": round(fair_pmt, 2),
        "fair_consignado_total": round(fair_total_contract, 2),
        "fair_remaining_balance": round(fair_remaining_balance, 2),
        "excess_paid_simple": excess_simple,
        "excess_paid_double": round(excess_simple * 2.0, 2),
        "net_overpayment_after_full_payoff": round(net_overpayment_vs_full_contract, 2),
    }


def benford_first_digit_audit(amounts: list[float]) -> dict[str, object]:
    """Teste Forense da Lei de Benford (1º dígito) para detecção de anomalias em extratos/lançamentos."""
    digits: list[int] = []
    for val in amounts:
        v = abs(float(val))
        if v <= 0 or math.isnan(v) or math.isinf(v):
            continue
        s = f"{v:.10e}"
        d = int(s[0])
        if 1 <= d <= 9:
            digits.append(d)

    n = len(digits)
    if n == 0:
        return {"n": 0, "mad": 0.0, "chi_square": 0.0, "conformity": "INSUFICIENTE", "distribution": {}}

    expected = {d: math.log10(1.0 + 1.0 / d) for d in range(1, 10)}
    observed = {d: digits.count(d) / n for d in range(1, 10)}

    mad = sum(abs(observed[d] - expected[d]) for d in range(1, 10)) / 9.0
    chi_sq = sum(((observed[d] * n - expected[d] * n) ** 2) / (expected[d] * n) for d in range(1, 10))

    # Critério clássico de Nigrini (Forensic Analytics) para MAD
    if n < 30:
        conformity = "AMOSTRA_PEQUENA"
    elif mad <= 0.006:
        conformity = "CONFORMIDADE_ESTREITA"
    elif mad <= 0.012:
        conformity = "CONFORMIDADE_ACEITAVEL"
    elif mad <= 0.015:
        conformity = "CONFORMIDADE_MARGINAL"
    else:
        conformity = "NAO_CONFORME_ALERTA_FORENSE"

    return {
        "n": n,
        "mad": round(mad, 5),
        "chi_square": round(chi_sq, 3),
        "conformity": conformity,
        "distribution": {
            str(d): {
                "observed_pct": round(observed[d] * 100.0, 2),
                "expected_pct": round(expected[d] * 100.0, 2),
                "diff_pp": round((observed[d] - expected[d]) * 100.0, 2),
            }
            for d in range(1, 10)
        },
    }


def calculate_fees_cascade_impact(embedded_fees: float, implied_monthly_rate_pct: float, total_installments: int) -> dict[str, float]:
    """Calcula o efeito cascata real dos juros compostos sobre tarifas/seguros financiados no principal."""
    if embedded_fees <= 0 or total_installments <= 0:
        return {
            "embedded_fees": 0.0,
            "monthly_fee_installment": 0.0,
            "total_cascade_cost": 0.0,
            "interest_on_fees": 0.0,
            "multiplier": 1.0,
        }
    r = max(0.0, implied_monthly_rate_pct) / 100.0
    pmt_fee = pmt_price(embedded_fees, r, total_installments)
    total_cost = pmt_fee * total_installments
    interest_only = max(0.0, total_cost - embedded_fees)
    return {
        "embedded_fees": round(embedded_fees, 2),
        "monthly_fee_installment": round(pmt_fee, 2),
        "total_cascade_cost": round(total_cost, 2),
        "interest_on_fees": round(interest_only, 2),
        "multiplier": round(total_cost / embedded_fees, 2),
    }


def simulate_overindebtedness_plan(
    net_monthly_income: float,
    essential_expenses: float,
    debts: list[dict[str, object]],
    plan_months: int = 60,
    grace_months: int = 0,
    max_commitment_pct: float = 35.0,
) -> dict[str, object]:
    """Plano de Pagamento de Superendividamento (Lei nº 14.181/2021 — art. 104-A do CDC).

    Preserva o Mínimo Existencial / despesas essenciais, respeita o prazo legal máximo de 60 meses
    (5 anos) com carência opcional de até 6 meses (180 dias) e faz rateio proporcional entre credores.
    """
    if net_monthly_income <= 0:
        raise ValueError("Renda líquida deve ser positiva.")
    months = max(1, min(60, int(plan_months)))
    grace = max(0, min(6, int(grace_months)))

    clean_debts: list[dict[str, float | str]] = []
    for d in debts:
        bal = float(d.get("balance", 0.0) or 0.0)
        cur_pmt = float(d.get("current_payment", 0.0) or 0.0)
        if bal <= 0 and cur_pmt <= 0:
            continue
        clean_debts.append(
            {
                "creditor": str(d.get("creditor") or "Credor").strip(),
                "modality": str(d.get("modality") or "Crédito").strip(),
                "balance": round(max(0.0, bal), 2),
                "current_payment": round(max(0.0, cur_pmt), 2),
            }
        )

    total_debt = round(sum(float(x["balance"]) for x in clean_debts), 2)
    total_current_pmt = round(sum(float(x["current_payment"]) for x in clean_debts), 2)
    current_commitment_pct = round((total_current_pmt / net_monthly_income) * 100.0, 2)

    surplus_after_essentials = max(0.0, net_monthly_income - max(0.0, essential_expenses))
    cap_by_pct = net_monthly_income * (max(5.0, min(70.0, max_commitment_pct)) / 100.0)
    available_monthly_capacity = round(min(surplus_after_essentials, cap_by_pct), 2)

    # Quanto paga integralmente em `months` sem novos juros vs. teto da capacidade mensal
    full_payoff_monthly_needed = (total_debt / months) if total_debt > 0 else 0.0
    proposed_monthly_total = round(min(available_monthly_capacity, full_payoff_monthly_needed), 2)
    total_plan_payment = round(proposed_monthly_total * months, 2)
    implied_haircut_amount = round(max(0.0, total_debt - total_plan_payment), 2)
    implied_haircut_pct = round((implied_haircut_amount / total_debt) * 100.0, 2) if total_debt > 0 else 0.0

    preserved_income = round(net_monthly_income - proposed_monthly_total, 2)
    monthly_relief = round(max(0.0, total_current_pmt - proposed_monthly_total), 2)

    allocations: list[dict[str, object]] = []
    for item in clean_debts:
        bal = float(item["balance"])
        cur_p = float(item["current_payment"])
        share = (bal / total_debt) if total_debt > 0 else (1.0 / max(1, len(clean_debts)))
        new_pmt = round(proposed_monthly_total * share, 2)
        new_total = round(new_pmt * months, 2)
        allocations.append(
            {
                "creditor": item["creditor"],
                "modality": item["modality"],
                "balance": bal,
                "current_payment": cur_p,
                "share_pct": round(share * 100.0, 2),
                "proposed_monthly_payment": new_pmt,
                "proposed_total_payment": new_total,
                "monthly_reduction": round(cur_p - new_pmt, 2),
            }
        )

    is_overindebted = (total_current_pmt > surplus_after_essentials) or (current_commitment_pct > max_commitment_pct)

    return {
        "net_monthly_income": round(net_monthly_income, 2),
        "essential_expenses": round(essential_expenses, 2),
        "surplus_after_essentials": round(surplus_after_essentials, 2),
        "available_monthly_capacity": available_monthly_capacity,
        "total_debt": total_debt,
        "total_current_payment": total_current_pmt,
        "current_commitment_pct": current_commitment_pct,
        "monthly_deficit_current": round(max(0.0, (essential_expenses + total_current_pmt) - net_monthly_income), 2),
        "plan_months": months,
        "grace_months": grace,
        "proposed_monthly_total": proposed_monthly_total,
        "proposed_commitment_pct": round((proposed_monthly_total / net_monthly_income) * 100.0, 2),
        "total_plan_payment": total_plan_payment,
        "implied_haircut_amount": implied_haircut_amount,
        "implied_haircut_pct": implied_haircut_pct,
        "preserved_income": preserved_income,
        "monthly_relief": monthly_relief,
        "is_overindebted": is_overindebted,
        "allocations": allocations,
    }
