import { useEffect, useMemo, useState } from 'react';
import { LuPencil, LuPlus, LuRefreshCw, LuSearch, LuTrash2, LuX } from 'react-icons/lu';

import { apiJson } from '@/utils/api';

const TYPE_LABELS = {
  ESTIMATE: 'Estimate',
  PAYMENT: 'Payment',
  EXPENSE: 'Expense',
};

const getToday = () => {
  const today = new Date();
  const month = String(today.getMonth() + 1).padStart(2, '0');
  const day = String(today.getDate()).padStart(2, '0');
  return `${today.getFullYear()}-${month}-${day}`;
};

const emptyForm = () => ({
  code: '',
  party_name: '',
  tx_by: '',
  tx_date: getToday(),
  expiry_date: '',
  amount: '',
  status: '',
  note: '',
});

const readRows = async txType => {
  const items = [];
  let page = 1;
  while (true) {
    const data = await apiJson(`/finance-transactions/?tx_type=${encodeURIComponent(txType)}&page=${page}&page_size=200`);
    if (Array.isArray(data)) return data.filter(row => row.tx_type === txType);
    const rows = Array.isArray(data?.results) ? data.results : [];
    items.push(...rows);
    if (!data?.next || !rows.length) break;
    page += 1;
  }
  return items.filter(row => row.tx_type === txType);
};

const formatDate = value => {
  if (!value) return '-';
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
};

const formatAmount = value => {
  const amount = Number(value);
  return Number.isFinite(amount)
    ? amount.toLocaleString('en-BD', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : '0.00';
};

const FinanceTransactionManager = ({ txType }) => {
  const typeLabel = TYPE_LABELS[txType];
  const isEstimate = txType === 'ESTIMATE';
  const isExpense = txType === 'EXPENSE';
  const partyLabel = isEstimate ? 'Client / Party' : isExpense ? 'Payee / Item' : 'Party';

  const [items, setItems] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [error, setError] = useState('');
  const [flash, setFlash] = useState('');
  const [search, setSearch] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [form, setForm] = useState(emptyForm);

  const load = async () => {
    setIsLoading(true);
    setError('');
    try {
      setItems(await readRows(txType));
    } catch (e) {
      setError(e instanceof Error ? e.message : `Failed to load ${typeLabel.toLowerCase()}s.`);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [txType]);

  useEffect(() => {
    if (!flash) return undefined;
    const timeout = setTimeout(() => setFlash(''), 5000);
    return () => clearTimeout(timeout);
  }, [flash]);

  const filteredItems = useMemo(() => {
    const query = search.trim().toLowerCase();
    return items.filter(row => {
      if (query && !`${row.code || ''} ${row.party_name || ''} ${row.tx_by || ''} ${row.status || ''} ${row.note || ''}`.toLowerCase().includes(query)) {
        return false;
      }
      if (dateFrom && row.tx_date < dateFrom) return false;
      if (dateTo && row.tx_date > dateTo) return false;
      return true;
    });
  }, [items, search, dateFrom, dateTo]);

  const openCreate = () => {
    setEditing(null);
    setForm(emptyForm());
    setError('');
    setFormOpen(true);
  };

  const openEdit = row => {
    setEditing(row);
    setForm({
      code: row.code || '',
      party_name: row.party_name || '',
      tx_by: row.tx_by || '',
      tx_date: row.tx_date || '',
      expiry_date: row.expiry_date || '',
      amount: row.amount ?? '',
      status: row.status || '',
      note: row.note || '',
    });
    setError('');
    setFormOpen(true);
  };

  const closeForm = () => {
    if (isSaving) return;
    setFormOpen(false);
    setEditing(null);
    setError('');
  };

  const save = async event => {
    event.preventDefault();
    setError('');
    const amount = Number(form.amount);
    if (!form.code.trim()) {
      setError('Transaction code is required.');
      return;
    }
    if (!form.tx_date) {
      setError('Transaction date is required.');
      return;
    }
    if (!Number.isFinite(amount) || amount < 0) {
      setError('Enter a valid non-negative amount.');
      return;
    }

    const payload = {
      code: form.code.trim(),
      tx_type: txType,
      party_name: form.party_name.trim(),
      tx_by: form.tx_by.trim(),
      tx_date: form.tx_date,
      expiry_date: isEstimate ? form.expiry_date || null : null,
      amount,
      status: form.status.trim(),
      note: form.note.trim(),
    };
    setIsSaving(true);
    try {
      if (editing?.id) {
        await apiJson(`/finance-transactions/${editing.id}/`, { method: 'PATCH', body: payload });
        setFlash(`${typeLabel} updated successfully.`);
      } else {
        await apiJson('/finance-transactions/', { method: 'POST', body: payload });
        setFlash(`${typeLabel} added successfully.`);
      }
      setFormOpen(false);
      setEditing(null);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : `Failed to save ${typeLabel.toLowerCase()}.`);
    } finally {
      setIsSaving(false);
    }
  };

  const remove = async () => {
    if (!deleteTarget?.id) return;
    setIsDeleting(true);
    setError('');
    try {
      await apiJson(`/finance-transactions/${deleteTarget.id}/`, { method: 'DELETE' });
      setFlash(`${typeLabel} deleted successfully.`);
      setDeleteTarget(null);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : `Failed to delete ${typeLabel.toLowerCase()}.`);
    } finally {
      setIsDeleting(false);
    }
  };

  const statusClass = status => {
    const normalized = String(status || '').toLowerCase();
    if (['accepted', 'paid', 'complete', 'completed'].includes(normalized)) return 'bg-success/10 text-success';
    if (['declined', 'failed', 'cancelled', 'canceled'].includes(normalized)) return 'bg-danger/10 text-danger';
    if (['pending', 'draft', 'expired'].includes(normalized)) return 'bg-warning/10 text-warning';
    return 'bg-default-200 text-default-600';
  };

  return (
    <>
      <div className="card">
        <div className="card-header flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <label className="relative">
              <LuSearch className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-default-400" />
              <input
                className="form-input form-input-sm ps-9"
                placeholder={`Search ${typeLabel.toLowerCase()}s...`}
                value={search}
                onChange={event => setSearch(event.target.value)}
              />
            </label>
            <label className="flex items-center gap-2 text-xs text-default-600">
              From
              <input type="date" className="form-input form-input-sm" value={dateFrom} onChange={event => setDateFrom(event.target.value)} />
            </label>
            <label className="flex items-center gap-2 text-xs text-default-600">
              To
              <input type="date" className="form-input form-input-sm" value={dateTo} onChange={event => setDateTo(event.target.value)} />
            </label>
            <button type="button" className="btn btn-sm bg-default-200 flex items-center gap-1" onClick={load} disabled={isLoading}>
              <LuRefreshCw className={`size-4 ${isLoading ? 'animate-spin' : ''}`} /> Refresh
            </button>
          </div>
          <button type="button" className="btn btn-sm bg-primary text-white flex items-center gap-1 whitespace-nowrap" onClick={openCreate}>
            <LuPlus className="size-4" /> Add {typeLabel}
          </button>
        </div>

        <div className="card-body">
          {flash ? <div className="mb-3 rounded-md border border-primary/20 bg-primary/10 px-4 py-3 text-sm text-default-800">{flash}</div> : null}
          {error && !formOpen && !deleteTarget ? <div className="mb-3 text-sm text-danger">{error}</div> : null}
          {isLoading ? <div className="py-5 text-center text-sm text-default-600">Loading {typeLabel.toLowerCase()}s...</div> : null}
          {!isLoading && filteredItems.length === 0 ? (
            <div className="py-5 text-center text-sm text-default-600">
              {search || dateFrom || dateTo ? 'No transactions match your filters.' : `No ${typeLabel.toLowerCase()}s found.`}
            </div>
          ) : null}
          {!isLoading && filteredItems.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-default-200">
                <thead className="bg-default-150">
                  <tr className="text-sm font-normal text-default-500">
                    <th className="px-3.5 py-3 text-start">{typeLabel} Code</th>
                    <th className="px-3.5 py-3 text-start">{partyLabel}</th>
                    <th className="px-3.5 py-3 text-start">{isExpense ? 'Recorded By' : `${typeLabel} By`}</th>
                    <th className="px-3.5 py-3 text-start">{isEstimate ? 'Estimate Date' : isExpense ? 'Expense Date' : 'Payment Date'}</th>
                    {isEstimate ? <th className="px-3.5 py-3 text-start">Expiry Date</th> : null}
                    <th className="px-3.5 py-3 text-start">Amount</th>
                    <th className="px-3.5 py-3 text-start">Status</th>
                    <th className="px-3.5 py-3 text-start">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-default-200">
                  {filteredItems.map(row => (
                    <tr key={row.id} className="text-sm text-default-800">
                      <td className="px-3.5 py-3 font-medium text-primary">{row.code}</td>
                      <td className="px-3.5 py-3">
                        <div>{row.party_name || '-'}</div>
                        {isExpense && row.note ? <div className="mt-0.5 max-w-xs truncate text-xs text-default-500">{row.note}</div> : null}
                      </td>
                      <td className="px-3.5 py-3">{row.tx_by || '-'}</td>
                      <td className="px-3.5 py-3 whitespace-nowrap">{formatDate(row.tx_date)}</td>
                      {isEstimate ? <td className="px-3.5 py-3 whitespace-nowrap">{formatDate(row.expiry_date)}</td> : null}
                      <td className="px-3.5 py-3 whitespace-nowrap">৳ {formatAmount(row.amount)}</td>
                      <td className="px-3.5 py-3">
                        <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium ${statusClass(row.status)}`}>
                          {row.status || '—'}
                        </span>
                      </td>
                      <td className="px-3.5 py-3">
                        <div className="flex items-center gap-2">
                          <button type="button" className="btn btn-xs bg-default-200 flex items-center gap-1" onClick={() => openEdit(row)}>
                            <LuPencil className="size-3.5" /> Edit
                          </button>
                          <button type="button" className="btn btn-xs bg-danger/10 text-danger flex items-center gap-1" onClick={() => { setError(''); setDeleteTarget(row); }}>
                            <LuTrash2 className="size-3.5" /> Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          <div className="mt-4 text-sm text-default-500">
            Showing <b>{filteredItems.length}</b> of <b>{items.length}</b> transactions
          </div>
        </div>
      </div>

      {formOpen || deleteTarget ? (
        <div
          className="fixed inset-0 z-[90] flex items-center justify-center bg-black/50 p-4"
          role="presentation"
          onMouseDown={event => {
            if (event.target === event.currentTarget && !isSaving && !isDeleting) {
              setFormOpen(false);
              setEditing(null);
              setDeleteTarget(null);
              setError('');
            }
          }}
        >
          <div className="card w-full max-w-xl border border-default-200 shadow-xl" role="dialog" aria-modal="true">
            {formOpen ? (
              <>
                <div className="card-header flex items-center justify-between">
                  <h3 className="font-semibold text-default-800">{editing ? `Edit ${typeLabel}` : `Add ${typeLabel}`}</h3>
                  <button type="button" className="btn size-8 bg-default-200" onClick={closeForm} disabled={isSaving} aria-label="Close dialog">
                    <LuX className="size-4" />
                  </button>
                </div>
                <form onSubmit={save}>
                  <div className="card-body space-y-4">
                    {error ? <div className="rounded-md border border-danger/20 bg-danger/10 px-4 py-3 text-sm text-danger">{error}</div> : null}
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                      <label className="block text-sm font-medium text-default-700">
                        Transaction Code
                        <input className="form-input mt-2 w-full" maxLength={32} value={form.code} onChange={event => setForm(current => ({ ...current, code: event.target.value }))} required disabled={isSaving} />
                      </label>
                      <label className="block text-sm font-medium text-default-700">
                        {partyLabel}
                        <input className="form-input mt-2 w-full" maxLength={160} value={form.party_name} onChange={event => setForm(current => ({ ...current, party_name: event.target.value }))} disabled={isSaving} />
                      </label>
                      <label className="block text-sm font-medium text-default-700">
                        {isExpense ? 'Recorded By' : `${typeLabel} By`}
                        <input className="form-input mt-2 w-full" maxLength={80} value={form.tx_by} onChange={event => setForm(current => ({ ...current, tx_by: event.target.value }))} disabled={isSaving} />
                      </label>
                      <label className="block text-sm font-medium text-default-700">
                        {isExpense ? 'Expense Date' : `${typeLabel} Date`}
                        <input type="date" className="form-input mt-2 w-full" value={form.tx_date} onChange={event => setForm(current => ({ ...current, tx_date: event.target.value }))} required disabled={isSaving} />
                      </label>
                      {isEstimate ? (
                        <label className="block text-sm font-medium text-default-700">
                          Expiry Date
                          <input type="date" className="form-input mt-2 w-full" value={form.expiry_date} onChange={event => setForm(current => ({ ...current, expiry_date: event.target.value }))} disabled={isSaving} />
                        </label>
                      ) : null}
                      <label className="block text-sm font-medium text-default-700">
                        Amount (৳)
                        <input type="number" min="0" step="0.01" className="form-input mt-2 w-full" value={form.amount} onChange={event => setForm(current => ({ ...current, amount: event.target.value }))} required disabled={isSaving} />
                      </label>
                      <label className="block text-sm font-medium text-default-700">
                        Status (optional)
                        <input className="form-input mt-2 w-full" maxLength={40} value={form.status} onChange={event => setForm(current => ({ ...current, status: event.target.value }))} disabled={isSaving} />
                      </label>
                      <label className="block text-sm font-medium text-default-700 sm:col-span-2">
                        Notes
                        <textarea className="form-textarea mt-2 w-full" rows={3} value={form.note} onChange={event => setForm(current => ({ ...current, note: event.target.value }))} disabled={isSaving} />
                      </label>
                    </div>
                  </div>
                  <div className="flex justify-end gap-2 px-4 pb-4">
                    <button type="button" className="btn bg-default-200" onClick={closeForm} disabled={isSaving}>Cancel</button>
                    <button type="submit" className="btn bg-primary text-white" disabled={isSaving}>
                      {isSaving ? 'Saving...' : editing ? 'Save Changes' : `Add ${typeLabel}`}
                    </button>
                  </div>
                </form>
              </>
            ) : (
              <>
                <div className="card-header flex items-center justify-between">
                  <h3 className="font-semibold text-default-800">Delete {typeLabel}</h3>
                  <button type="button" className="btn size-8 bg-default-200" onClick={() => setDeleteTarget(null)} disabled={isDeleting} aria-label="Close dialog">
                    <LuX className="size-4" />
                  </button>
                </div>
                <div className="card-body">
                  {error ? <div className="mb-4 rounded-md border border-danger/20 bg-danger/10 px-4 py-3 text-sm text-danger">{error}</div> : null}
                  <p className="text-sm text-default-600">
                    Delete <strong>{deleteTarget?.code}</strong> ({deleteTarget?.party_name || typeLabel.toLowerCase()})?
                  </p>
                </div>
                <div className="flex justify-end gap-2 px-4 pb-4">
                  <button type="button" className="btn bg-default-200" onClick={() => setDeleteTarget(null)} disabled={isDeleting}>Cancel</button>
                  <button type="button" className="btn bg-danger text-white" onClick={remove} disabled={isDeleting}>
                    {isDeleting ? 'Deleting...' : 'Delete'}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      ) : null}
    </>
  );
};

export default FinanceTransactionManager;
