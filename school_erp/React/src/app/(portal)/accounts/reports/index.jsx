import { useCallback, useEffect, useState } from 'react';
import { LuPrinter, LuRefreshCw } from 'react-icons/lu';
import { Navigate } from 'react-router';

import PageBreadcrumb from '@/components/PageBreadcrumb';
import PageMeta from '@/components/PageMeta';
import { apiJson } from '@/utils/api';
import { authStorage } from '@/utils/auth';
import { canPortal } from '@/utils/portalPermissions';

const PAYMENT_METHODS = [
  ['CASH', 'Cash'],
  ['BKASH', 'bKash'],
  ['NAGAD', 'Nagad'],
  ['BANK', 'Bank'],
  ['OTHER', 'Other'],
];

const localDate = date => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

const currentMonthRange = () => {
  const today = new Date();
  return {
    start_date: localDate(new Date(today.getFullYear(), today.getMonth(), 1)),
    end_date: localDate(today),
  };
};

const money = value => {
  const amount = Number(value);
  return Number.isFinite(amount)
    ? `৳${amount.toLocaleString('en-BD', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : '৳0.00';
};

const formatDate = value => {
  if (!value) return '—';
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
};

const FinancialReports = () => {
  const [draftRange, setDraftRange] = useState(currentMonthRange);
  const [appliedRange, setAppliedRange] = useState(currentMonthRange);
  const [report, setReport] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const canView = canPortal('/portal/accounts/reports', 'view');

  const loadReport = useCallback(async () => {
    if (!authStorage.getAccess() || !canView) return;
    setIsLoading(true);
    setError('');
    try {
      const query = new URLSearchParams(appliedRange);
      const data = await apiJson(`/finance-reports/summary/?${query.toString()}`);
      setReport(data);
    } catch (exception) {
      setError(exception instanceof Error ? exception.message : 'Failed to load financial report.');
    } finally {
      setIsLoading(false);
    }
  }, [appliedRange, canView]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const applyRange = () => {
    if (!draftRange.start_date || !draftRange.end_date) {
      setError('Select both a start date and an end date.');
      return;
    }
    if (draftRange.start_date > draftRange.end_date) {
      setError('Start Date cannot be later than End Date.');
      return;
    }
    setAppliedRange({ ...draftRange });
  };

  const applyToday = () => {
    const today = localDate(new Date());
    const range = { start_date: today, end_date: today };
    setDraftRange(range);
    setAppliedRange(range);
  };

  const applyThisMonth = () => {
    const range = currentMonthRange();
    setDraftRange(range);
    setAppliedRange(range);
  };

  if (!authStorage.getAccess()) {
    return <Navigate to="/portal" replace state={{ error: 'Please sign in to continue.' }} />;
  }
  if (!canView) return <Navigate to="/portal/dashboard" replace />;

  const paymentTotals = report?.by_payment_method || {};
  const cashbook = Array.isArray(report?.cashbook) ? report.cashbook : [];
  const summaryCards = [
    ['Total Income', report?.total_income, 'text-success'],
    ['Fee Collection', report?.total_fee_income, 'text-primary'],
    ['Total Expenses', report?.total_expenses, 'text-danger'],
    ['Net Balance', report?.net_balance, Number(report?.net_balance || 0) >= 0 ? 'text-success' : 'text-danger'],
  ];

  return (
    <>
      <PageMeta title="Financial Reports" />
      <main>
        <PageBreadcrumb title="Financial Reports" subtitle="Accounts" />

        <div className="mb-4 flex flex-wrap items-end justify-between gap-3 print:hidden">
          <div className="flex flex-wrap items-end gap-3">
            <label className="text-sm font-medium text-default-700">
              Start Date
              <input
                className="form-input mt-1 block"
                type="date"
                value={draftRange.start_date}
                onChange={event => setDraftRange(current => ({ ...current, start_date: event.target.value }))}
              />
            </label>
            <label className="text-sm font-medium text-default-700">
              End Date
              <input
                className="form-input mt-1 block"
                type="date"
                value={draftRange.end_date}
                onChange={event => setDraftRange(current => ({ ...current, end_date: event.target.value }))}
              />
            </label>
            <button type="button" className="btn btn-sm bg-primary text-white" onClick={applyRange}>Apply</button>
            <button
              type="button"
              className="btn btn-sm bg-default-100"
              onClick={() => {
                setError('');
                applyToday();
              }}
            >
              Today
            </button>
            <button
              type="button"
              className="btn btn-sm bg-default-100"
              onClick={() => {
                setError('');
                applyThisMonth();
              }}
            >
              This Month
            </button>
          </div>
          <div className="flex gap-2">
            <button type="button" className="btn btn-sm bg-default-100 flex items-center gap-1" onClick={loadReport} disabled={isLoading}>
              <LuRefreshCw className={`size-4 ${isLoading ? 'animate-spin' : ''}`} /> Refresh
            </button>
            <button type="button" className="btn btn-sm bg-primary text-white flex items-center gap-1" onClick={() => window.print()}>
              <LuPrinter className="size-4" /> Print Report
            </button>
          </div>
        </div>

        {error ? (
          <div className="mb-4 rounded-md border border-danger/20 bg-danger/10 px-4 py-3 text-sm text-danger" role="alert">
            {error}
          </div>
        ) : null}

        <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {summaryCards.map(([label, value, color]) => (
            <section key={label} className="card">
              <div className="px-5 py-4">
                <p className="text-sm text-default-500">{label}</p>
                <p className={`mt-2 text-2xl font-semibold ${color}`}>
                  {isLoading && !report ? '…' : money(value)}
                </p>
              </div>
            </section>
          ))}
        </div>

        <section className="card mb-4">
          <div className="card-header flex flex-wrap items-center justify-between gap-2">
            <h2 className="card-title">Payment Method Breakdown</h2>
            <p className="text-xs text-default-500">
              {formatDate(report?.start_date || appliedRange.start_date)} – {formatDate(report?.end_date || appliedRange.end_date)}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3 px-5 pb-5 sm:grid-cols-3 lg:grid-cols-5">
            {PAYMENT_METHODS.map(([method, label]) => (
              <div key={method} className="rounded-md border border-default-200 bg-default-50 px-4 py-3">
                <p className="text-sm text-default-500">{label}</p>
                <p className="mt-1 font-semibold text-default-900">{money(paymentTotals[method])}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <h2 className="card-title">Daily Cashbook</h2>
          </div>
          <div className="mx-5 mb-5 overflow-x-auto rounded-md border border-default-200">
            <table className="min-w-full divide-y divide-default-200">
              <thead className="bg-default-50 text-sm font-semibold text-default-800">
                <tr>
                  {['Date', 'Type / Direction', 'Category / Source', 'Description', 'Amount'].map(label => (
                    <th key={label} className="px-3.5 py-3 text-start">{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-default-200">
                {isLoading ? (
                  <tr><td colSpan={5} className="px-4 py-8 text-center text-sm text-default-500">Loading report…</td></tr>
                ) : cashbook.length ? cashbook.map((row, index) => {
                  const isIncome = row.direction === 'IN';
                  return (
                    <tr key={`${row.date}-${row.type}-${index}`} className="text-sm text-default-800">
                      <td className="whitespace-nowrap px-3.5 py-3">{formatDate(row.date)}</td>
                      <td className="px-3.5 py-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${isIncome ? 'bg-success/10 text-success' : 'bg-danger/10 text-danger'}`}>
                            {row.direction}
                          </span>
                          <span>{row.type === 'FEE_PAYMENT' ? 'Fee Payment' : row.type}</span>
                        </div>
                      </td>
                      <td className="px-3.5 py-3">{row.category || '—'}</td>
                      <td className="min-w-56 px-3.5 py-3">{row.description || '—'}</td>
                      <td className={`whitespace-nowrap px-3.5 py-3 font-semibold ${isIncome ? 'text-success' : 'text-danger'}`}>
                        {isIncome ? '+' : '−'}{money(row.amount)}
                      </td>
                    </tr>
                  );
                }) : (
                  <tr><td colSpan={5} className="px-4 py-10 text-center text-sm text-default-500">No cashbook entries for this date range.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </>
  );
};

export default FinancialReports;
