import { fromCents, toCents } from './pos';

export interface CreditStatusMetrics {
  balanceCents: number;
  limitCents: number;
  utilizationPercent: number;
  isOverLimit: boolean;
  isNearLimit: boolean;
  remainingCreditDzd: string;
}

/**
 * Evaluate customer receivable balance against credit limit using integer centimes only.
 */
export function evaluateCustomerCredit(
  currentBalanceDzd: string,
  creditLimitDzd: string
): CreditStatusMetrics {
  const balanceCents = toCents(currentBalanceDzd || '0');
  const limitCents = toCents(creditLimitDzd || '0');
  if (limitCents <= 0) {
    return {
      balanceCents,
      limitCents,
      utilizationPercent: 0,
      isOverLimit: false,
      isNearLimit: false,
      remainingCreditDzd: '0.00',
    };
  }
  const utilizationPercent = Math.min(
    999,
    Math.round((balanceCents * 100) / limitCents)
  );
  const isOverLimit = balanceCents > limitCents;
  const isNearLimit = !isOverLimit && utilizationPercent >= 80;
  const remainingCents = Math.max(0, limitCents - balanceCents);
  return {
    balanceCents,
    limitCents,
    utilizationPercent,
    isOverLimit,
    isNearLimit,
    remainingCreditDzd: fromCents(remainingCents),
  };
}

/**
 * Compute P&L gross profit, net profit, and net margin percentage deterministically in centimes.
 */
export function computePnlTotals(params: {
  netSalesDzd: string;
  cogsDzd: string;
  otherIncomeDzd: string;
  operatingExpensesDzd: string;
}): {
  grossProfitDzd: string;
  netProfitDzd: string;
  netMarginPercent: number;
} {
  const netSales = toCents(params.netSalesDzd || '0');
  const cogs = toCents(params.cogsDzd || '0');
  const otherInc = toCents(params.otherIncomeDzd || '0');
  const opExp = toCents(params.operatingExpensesDzd || '0');

  const grossProfit = netSales - cogs;
  const netProfit = grossProfit + otherInc - opExp;
  const netMarginPercent =
    netSales > 0 ? Math.round((netProfit * 1000) / netSales) / 10 : 0;

  return {
    grossProfitDzd: fromCents(grossProfit),
    netProfitDzd: fromCents(netProfit),
    netMarginPercent,
  };
}
