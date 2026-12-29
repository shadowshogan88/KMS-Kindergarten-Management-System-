import { useCallback, useEffect, useMemo, useState } from 'react';
import { LuCreditCard, LuFileText, LuPencil, LuPlus, LuPrinter, LuRefreshCw, LuSearch, LuTrash2, LuX } from 'react-icons/lu';
import { Navigate } from 'react-router';

import PageBreadcrumb from '@/components/PageBreadcrumb';
import PageMeta from '@/components/PageMeta';
import { apiJson } from '@/utils/api';
import { authStorage } from '@/utils/auth';
import { canPortal } from '@/utils/portalPermissions';

const PAYMENT_METHODS = ['CASH', 'BKASH', 'NAGAD', 'BANK', 'OTHER'];
const STATUSES = ['UNPAID', 'PARTIAL', 'PAID', 'CANCELLED'];

const todayISO = () => {
  const today = new Date();
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
};

const relatedId = value => (typeof value === 'object' && value ? value.id : value);
const studentLabel = student =>
  student?.student_name
  || student?.full_name
  || `${student?.first_name || ''} ${student?.last_name || ''}`.trim()
  || `Student #${relatedId(student?.student) || student?.id || ''}`;
const money = value => {
  const amount = Number(value);
  return Number.isFinite(amount)
    ? `৳${amount.toLocaleString('en-BD', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : '৳0.00';
};
const amountValue = value => {
  const amount = Number(value);
  return Number.isFinite(amount) ? amount : 0;
};
const invoiceDue = invoice => Math.max(
  0,
  amountValue(invoice?.due_amount ?? (amountValue(invoice?.amount) - amountValue(invoice?.discount)))
    - amountValue(invoice?.paid_amount),
);
const formatDate = value => {
  if (!value) return '-';
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
};

const readRows = async path => {
  const rows = [];
  let page = 1;
  while (true) {
    const separator = path.includes('?') ? '&' : '?';
    const data = await apiJson(`${path}${separator}page=${page}&page_size=200`);
    if (Array.isArray(data)) return data;
    const pageRows = Array.isArray(data?.results) ? data.results : [];
    rows.push(...pageRows);
    if (!data?.next || !pageRows.length) return rows;
    page += 1;
  }
};

const EmptyState = ({ children }) => (
  <div className="px-4 py-10 text-center text-sm text-default-500">{children}</div>
);

const OverlayModal = ({ title, onClose, children, wide = false }) => (
  <div
    className="fixed inset-0 z-[90] flex items-center justify-center bg-black/50 p-4"
    role="presentation"
    onMouseDown={event => {
      if (event.target === event.currentTarget) onClose();
    }}
  >
    <section
      className={`max-h-[92vh] w-full overflow-y-auto rounded-lg bg-white shadow-xl dark:bg-default-900 ${wide ? 'max-w-3xl' : 'max-w-xl'}`}
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <header className="flex items-center justify-between border-b border-default-200 px-5 py-4">
        <h2 className="text-base font-semibold text-default-900">{title}</h2>
        <button type="button" onClick={onClose} className="btn btn-xs bg-default-100 p-2" aria-label="Close">
          <LuX className="size-4" />
        </button>
      </header>
      {children}
    </section>
  </div>
);

const StatusBadge = ({ status }) => {
  const styles = {
    UNPAID: 'bg-danger/10 text-danger',
    PARTIAL: 'bg-warning/10 text-warning',
    PAID: 'bg-success/10 text-success',
    CANCELLED: 'bg-default-200 text-default-600',
  };
  return (
    <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${styles[status] || styles.CANCELLED}`}>
      {status || 'UNPAID'}
    </span>
  );
};

const emptyInvoiceForm = () => ({
  student: '',
  fee_head: '',
  title: '',
  due_date: todayISO(),
  amount: '',
  discount: '0',
});

const emptyHeadForm = () => ({
  name: '',
  default_amount: '',
  classroom: '',
  is_recurring: true,
  is_active: true,
});

const emptyBulkForm = () => ({
  classroom: '',
  fee_head: '',
  title: '',
  due_date: todayISO(),
  amount: '',
});

const emptyPaymentForm = invoice => ({
  invoice: invoice?.id ? String(invoice.id) : '',
  amount: invoice ? invoiceDue(invoice).toFixed(2) : '',
  payment_method: 'CASH',
  payment_date: todayISO(),
  reference_no: '',
  note: '',
});

const PortalFeeManagement = () => {
  const [activeTab, setActiveTab] = useState('invoices');
  const [invoices, setInvoices] = useState([]);
  const [classrooms, setClassrooms] = useState([]);
  const [students, setStudents] = useState([]);
  const [feeHeads, setFeeHeads] = useState([]);
  const [payments, setPayments] = useState([]);
  const [invoiceLookup, setInvoiceLookup] = useState(new Map());
  const [search, setSearch] = useState('');
  const [classroomFilter, setClassroomFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isHistoryLoading, setIsHistoryLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [error, setError] = useState('');
  const [modalError, setModalError] = useState('');
  const [flash, setFlash] = useState('');
  const [modal, setModal] = useState('');
  const [editing, setEditing] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [paymentTarget, setPaymentTarget] = useState(null);
  const [receiptTarget, setReceiptTarget] = useState(null);
  const [invoiceForm, setInvoiceForm] = useState(emptyInvoiceForm);
  const [headForm, setHeadForm] = useState(emptyHeadForm);
  const [bulkForm, setBulkForm] = useState(emptyBulkForm);
  const [paymentForm, setPaymentForm] = useState(() => emptyPaymentForm(null));

  const canView = canPortal('/portal/accounts/fees', 'view');
  const canCreate = canPortal('/portal/accounts/fees', 'create');
  const canEdit = canPortal('/portal/accounts/fees', 'edit');
  const canDelete = canPortal('/portal/accounts/fees', 'delete');

  const loadInvoices = useCallback(async () => {
    if (!authStorage.getAccess() || !canView) return;
    setIsLoading(true);
    setError('');
    try {
      const query = new URLSearchParams();
      if (search.trim()) query.set('q', search.trim());
      if (classroomFilter) query.set('classroom', classroomFilter);
      if (statusFilter) query.set('status', statusFilter);
      const suffix = query.toString();
      setInvoices(await readRows(`/fee-invoices/${suffix ? `?${suffix}` : ''}`));
    } catch (exception) {
      setError(exception instanceof Error ? exception.message : 'Failed to load fee invoices.');
    } finally {
      setIsLoading(false);
    }
  }, [canView, classroomFilter, search, statusFilter]);

  const loadLookups = useCallback(async () => {
    if (!authStorage.getAccess() || !canView) return;
    try {
      const [classroomRows, studentRows, feeHeadRows] = await Promise.all([
        readRows('/classrooms/'),
        readRows('/students/'),
        readRows('/fee-heads/'),
      ]);
      setClassrooms(classroomRows);
      setStudents(studentRows);
      setFeeHeads(feeHeadRows);
    } catch (exception) {
      setError(exception instanceof Error ? exception.message : 'Failed to load fee management options.');
    }
  }, [canView]);

  const loadPaymentHistory = useCallback(async () => {
    if (!authStorage.getAccess() || !canView) return;
    setIsHistoryLoading(true);
    setError('');
    try {
      const [paymentRows, invoiceRows] = await Promise.all([
        readRows('/fee-payments/'),
        readRows('/fee-invoices/'),
      ]);
      setPayments(paymentRows);
      setInvoiceLookup(new Map(invoiceRows.map(invoice => [String(invoice.id), invoice])));
    } catch (exception) {
      setError(exception instanceof Error ? exception.message : 'Failed to load payment history.');
    } finally {
      setIsHistoryLoading(false);
    }
  }, [canView]);

  useEffect(() => {
    loadLookups();
  }, [loadLookups]);

  useEffect(() => {
    const timeout = setTimeout(loadInvoices, search.trim() ? 350 : 0);
    return () => clearTimeout(timeout);
  }, [loadInvoices]);

  useEffect(() => {
    if (activeTab === 'history') loadPaymentHistory();
  }, [activeTab, loadPaymentHistory]);

  useEffect(() => {
    if (!flash) return undefined;
    const timeout = setTimeout(() => setFlash(''), 5000);
    return () => clearTimeout(timeout);
  }, [flash]);

  const totals = useMemo(() => invoices.reduce((summary, invoice) => {
    summary.invoiced += amountValue(invoice.amount);
    summary.collected += amountValue(invoice.paid_amount);
    summary.due += invoiceDue(invoice);
    return summary;
  }, { invoiced: 0, collected: 0, due: 0 }), [invoices]);

  const closeModal = () => {
    if (isSaving || isDeleting) return;
    document.body.classList.remove('fee-receipt-printing');
    setModal('');
    setModalError('');
    setEditing(null);
    setDeleteTarget(null);
    setPaymentTarget(null);
    setReceiptTarget(null);
  };

  const printReceipt = () => {
    const cleanup = () => document.body.classList.remove('fee-receipt-printing');
    document.body.classList.add('fee-receipt-printing');
    window.addEventListener('afterprint', cleanup, { once: true });
    window.print();
  };

  const openNewInvoice = () => {
    setEditing(null);
    setInvoiceForm(emptyInvoiceForm());
    setModalError('');
    setModal('invoice');
  };

  const openEditInvoice = invoice => {
    setEditing(invoice);
    setInvoiceForm({
      student: String(relatedId(invoice.student) || ''),
      fee_head: invoice.fee_head ? String(relatedId(invoice.fee_head)) : '',
      title: invoice.title || '',
      due_date: invoice.due_date || todayISO(),
      amount: invoice.amount ?? '',
      discount: invoice.discount ?? '0',
    });
    setModalError('');
    setModal('invoice');
  };

  const openNewFeeHead = () => {
    setEditing(null);
    setHeadForm(emptyHeadForm());
    setModalError('');
    setModal('head');
  };

  const openEditFeeHead = feeHead => {
    setEditing(feeHead);
    setHeadForm({
      name: feeHead.name || '',
      default_amount: feeHead.default_amount ?? '',
      classroom: feeHead.classroom ? String(relatedId(feeHead.classroom)) : '',
      is_recurring: Boolean(feeHead.is_recurring),
      is_active: Boolean(feeHead.is_active),
    });
    setModalError('');
    setModal('head');
  };

  const openBulkGenerate = () => {
    setBulkForm(emptyBulkForm());
    setModalError('');
    setModal('bulk');
  };

  const openCollectPayment = invoice => {
    setPaymentTarget(invoice);
    setPaymentForm(emptyPaymentForm(invoice));
    setModalError('');
    setModal('payment');
  };

  const saveInvoice = async event => {
    event.preventDefault();
    setModalError('');
    const amount = Number(invoiceForm.amount);
    const discount = Number(invoiceForm.discount || 0);
    if (!invoiceForm.student || !invoiceForm.title.trim() || !invoiceForm.due_date) {
      setModalError('Student, title, and due date are required.');
      return;
    }
    if (!Number.isFinite(amount) || amount < 0 || !Number.isFinite(discount) || discount < 0 || discount > amount) {
      setModalError('Enter valid amounts. Discount cannot exceed the invoice amount.');
      return;
    }
    setIsSaving(true);
    try {
      const payload = {
        student: Number(invoiceForm.student),
        fee_head: invoiceForm.fee_head ? Number(invoiceForm.fee_head) : null,
        title: invoiceForm.title.trim(),
        due_date: invoiceForm.due_date,
        amount,
        discount,
      };
      if (editing?.id) {
        await apiJson(`/fee-invoices/${editing.id}/`, { method: 'PATCH', body: payload });
        setFlash('Invoice updated successfully.');
      } else {
        await apiJson('/fee-invoices/', { method: 'POST', body: payload });
        setFlash('Invoice created successfully.');
      }
      setModal('');
      await loadInvoices();
    } catch (exception) {
      setModalError(exception instanceof Error ? exception.message : 'Failed to save invoice.');
    } finally {
      setIsSaving(false);
    }
  };

  const saveFeeHead = async event => {
    event.preventDefault();
    setModalError('');
    const defaultAmount = Number(headForm.default_amount);
    if (!headForm.name.trim() || !Number.isFinite(defaultAmount) || defaultAmount < 0) {
      setModalError('Enter a fee name and a valid non-negative default amount.');
      return;
    }
    setIsSaving(true);
    try {
      const payload = {
        name: headForm.name.trim(),
        default_amount: defaultAmount,
        classroom: headForm.classroom ? Number(headForm.classroom) : null,
        is_recurring: headForm.is_recurring,
        is_active: headForm.is_active,
      };
      if (editing?.id) {
        await apiJson(`/fee-heads/${editing.id}/`, { method: 'PATCH', body: payload });
        setFlash('Fee head updated successfully.');
      } else {
        await apiJson('/fee-heads/', { method: 'POST', body: payload });
        setFlash('Fee head created successfully.');
      }
      setModal('');
      await loadLookups();
    } catch (exception) {
      setModalError(exception instanceof Error ? exception.message : 'Failed to save fee head.');
    } finally {
      setIsSaving(false);
    }
  };

  const generateInvoices = async event => {
    event.preventDefault();
    setModalError('');
    const amount = Number(bulkForm.amount);
    if (!bulkForm.classroom || !bulkForm.fee_head || !bulkForm.title.trim() || !bulkForm.due_date || !Number.isFinite(amount) || amount < 0) {
      setModalError('Complete every field with a valid amount to generate invoices.');
      return;
    }
    setIsSaving(true);
    try {
      const result = await apiJson('/fee-invoices/bulk-generate/', {
        method: 'POST',
        body: {
          classroom: Number(bulkForm.classroom),
          fee_head: Number(bulkForm.fee_head),
          title: bulkForm.title.trim(),
          due_date: bulkForm.due_date,
          amount,
        },
      });
      setModal('');
      setFlash(`Bulk generation complete: ${result.created || 0} created, ${result.skipped || 0} skipped.`);
      await loadInvoices();
    } catch (exception) {
      setModalError(exception instanceof Error ? exception.message : 'Failed to generate invoices.');
    } finally {
      setIsSaving(false);
    }
  };

  const submitPayment = async event => {
    event.preventDefault();
    setModalError('');
    const amount = Number(paymentForm.amount);
    if (!paymentTarget || !Number.isFinite(amount) || amount <= 0 || !paymentForm.payment_date) {
      setModalError('Enter a valid payment amount and payment date.');
      return;
    }
    if (amount > invoiceDue(paymentTarget) + 0.001) {
      setModalError('Payment cannot exceed the remaining due amount.');
      return;
    }
    setIsSaving(true);
    try {
      await apiJson('/fee-payments/', {
        method: 'POST',
        body: {
          invoice: Number(paymentTarget.id),
          amount,
          payment_method: paymentForm.payment_method,
          payment_date: paymentForm.payment_date,
          reference_no: paymentForm.reference_no.trim(),
          note: paymentForm.note.trim(),
        },
      });
      setModal('');
      setFlash('Payment recorded successfully.');
      await Promise.all([loadInvoices(), loadPaymentHistory()]);
    } catch (exception) {
      setModalError(exception instanceof Error ? exception.message : 'Failed to record payment.');
    } finally {
      setIsSaving(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget?.row?.id) return;
    setIsDeleting(true);
    setModalError('');
    const { type, row } = deleteTarget;
    const endpoint = type === 'invoice' ? 'fee-invoices' : type === 'head' ? 'fee-heads' : 'fee-payments';
    try {
      await apiJson(`/${endpoint}/${row.id}/`, { method: 'DELETE' });
      setModal('');
      setDeleteTarget(null);
      setFlash(type === 'payment' ? 'Payment deleted and invoice balance updated.' : `${type === 'head' ? 'Fee head' : 'Invoice'} deleted.`);
      if (type === 'head') {
        await loadLookups();
      } else {
        await loadInvoices();
        if (activeTab === 'history' || type === 'payment') await loadPaymentHistory();
      }
    } catch (exception) {
      setModalError(exception instanceof Error ? exception.message : 'Unable to delete this record.');
    } finally {
      setIsDeleting(false);
    }
  };

  const feeHeadForInvoice = value => feeHeads.find(item => String(item.id) === String(value));
  const invoiceForPayment = payment => invoiceLookup.get(String(relatedId(payment.invoice)));
  const studentForInvoice = invoice => studentLabel(invoice);
  const classNameForInvoice = invoice => invoice.classroom_name || '—';
  const schoolName = authStorage.getUser()?.school_name || authStorage.getUser()?.school?.name || 'TinyTrack Kindergarten';

  if (!authStorage.getAccess()) {
    return <Navigate to="/portal" replace state={{ error: 'Please sign in to continue.' }} />;
  }
  if (!canView) return <Navigate to="/portal/dashboard" replace />;

  return (
    <>
      <PageMeta title="Fee Management" />
      <style>{`
        @media print {
          body.fee-receipt-printing * { visibility: hidden !important; }
          body.fee-receipt-printing #fee-receipt-print,
          body.fee-receipt-printing #fee-receipt-print * { visibility: visible !important; }
          body.fee-receipt-printing #fee-receipt-print { display: block !important; position: fixed; inset: 0; width: 100%; padding: 24px; background: #fff; color: #111; }
        }
      `}</style>
      <main>
        <PageBreadcrumb title="Fee Management" subtitle="Accounts" />

        {flash ? (
          <div className="mb-4 rounded-md border border-success/20 bg-success/10 px-4 py-3 text-sm text-default-800" role="status">
            {flash}
          </div>
        ) : null}
        {error ? (
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-md border border-danger/20 bg-danger/10 px-4 py-3 text-sm text-danger" role="alert">
            <span>{error}</span>
            <button type="button" className="btn btn-xs bg-default-100" onClick={() => {
              setError('');
              if (activeTab === 'history') loadPaymentHistory();
              else if (activeTab === 'heads') loadLookups();
              else loadInvoices();
            }}>
              Retry
            </button>
          </div>
        ) : null}

        <div className="mb-4 flex flex-wrap gap-2 border-b border-default-200">
          {[
            ['invoices', 'Invoices & Due List'],
            ['heads', 'Fee Heads'],
            ['history', 'Payment History'],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveTab(key)}
              className={`border-b-2 px-4 py-3 text-sm font-semibold ${activeTab === key ? 'border-primary text-primary' : 'border-transparent text-default-500 hover:text-default-800'}`}
              aria-current={activeTab === key ? 'page' : undefined}
            >
              {label}
            </button>
          ))}
        </div>

        {activeTab === 'invoices' ? (
          <>
            <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
              {[
                ['Total Invoiced', totals.invoiced, LuFileText, 'text-primary'],
                ['Total Collected', totals.collected, LuCreditCard, 'text-success'],
                ['Total Due', totals.due, LuCreditCard, 'text-warning'],
              ].map(([label, value, Icon, color]) => (
                <div key={label} className="card">
                  <div className="flex items-center gap-4 px-5 py-4">
                    <span className={`flex size-11 items-center justify-center rounded-lg bg-default-100 ${color}`}>
                      <Icon className="size-5" />
                    </span>
                    <div>
                      <p className="text-sm text-default-500">{label}</p>
                      <p className="mt-1 text-xl font-semibold text-default-900">{money(value)}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>

            <section className="card">
              <div className="card-header flex flex-wrap items-center justify-between gap-3">
                <h2 className="card-title">Invoices & Due List</h2>
                <div className="flex flex-wrap items-center gap-2">
                  <label className="relative">
                    <LuSearch className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-default-400" />
                    <input
                      className="form-input w-56 ps-9"
                      value={search}
                      onChange={event => setSearch(event.target.value)}
                      placeholder="Search invoices..."
                      aria-label="Search invoices"
                    />
                  </label>
                  <select className="form-input w-auto min-w-44" value={classroomFilter} onChange={event => setClassroomFilter(event.target.value)} aria-label="Filter by classroom">
                    <option value="">All Classrooms</option>
                    {classrooms.map(classroom => <option key={classroom.id} value={classroom.id}>{classroom.name}</option>)}
                  </select>
                  <select className="form-input w-auto" value={statusFilter} onChange={event => setStatusFilter(event.target.value)} aria-label="Filter by status">
                    <option value="">All Statuses</option>
                    {STATUSES.map(status => <option key={status} value={status}>{status}</option>)}
                  </select>
                  <button type="button" className="btn btn-sm bg-default-100 flex items-center gap-1" onClick={loadInvoices} disabled={isLoading}>
                    <LuRefreshCw className={`size-4 ${isLoading ? 'animate-spin' : ''}`} /> Refresh
                  </button>
                  {canCreate ? (
                    <>
                      <button type="button" className="btn btn-sm bg-default-100 flex items-center gap-1" onClick={openBulkGenerate}>
                        <LuFileText className="size-4" /> Bulk Generate
                      </button>
                      <button type="button" className="btn btn-sm bg-primary text-white flex items-center gap-1" onClick={openNewInvoice}>
                        <LuPlus className="size-4" /> New Invoice
                      </button>
                    </>
                  ) : null}
                </div>
              </div>
              <div className="mx-5 mb-5 overflow-x-auto rounded-md border border-default-200">
                <table className="min-w-full divide-y divide-default-200">
                  <thead className="bg-default-50 text-sm font-semibold text-default-800">
                    <tr>
                      {['Invoice No', 'Student', 'Title', 'Due Date', 'Amount', 'Discount', 'Paid', 'Due', 'Status', 'Actions'].map(label => (
                        <th key={label} className="px-3.5 py-3 text-start">{label}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-default-200">
                    {isLoading ? (
                      <tr><td colSpan={10} className="px-4 py-8 text-center text-sm text-default-500">Loading invoices…</td></tr>
                    ) : invoices.length ? invoices.map(invoice => (
                      <tr key={invoice.id} className="whitespace-nowrap text-sm text-default-800">
                        <td className="px-3.5 py-3 font-semibold">{invoice.invoice_no || `#${invoice.id}`}</td>
                        <td className="px-3.5 py-3">{studentForInvoice(invoice)}</td>
                        <td className="px-3.5 py-3">{invoice.title}</td>
                        <td className="px-3.5 py-3">{formatDate(invoice.due_date)}</td>
                        <td className="px-3.5 py-3">{money(invoice.amount)}</td>
                        <td className="px-3.5 py-3">{money(invoice.discount)}</td>
                        <td className="px-3.5 py-3">{money(invoice.paid_amount)}</td>
                        <td className="px-3.5 py-3 font-semibold">{money(invoiceDue(invoice))}</td>
                        <td className="px-3.5 py-3"><StatusBadge status={invoice.status} /></td>
                        <td className="px-3.5 py-3">
                          <div className="flex items-center gap-1.5">
                            {canCreate ? (
                              <button
                                type="button"
                                className="btn btn-xs bg-success/10 text-success flex items-center gap-1"
                                onClick={() => openCollectPayment(invoice)}
                                disabled={invoiceDue(invoice) <= 0 || invoice.status === 'CANCELLED'}
                              >
                                <LuCreditCard className="size-3.5" /> Collect Payment
                              </button>
                            ) : null}
                            <button type="button" className="btn btn-xs bg-default-100 flex items-center gap-1" onClick={() => {
                              setReceiptTarget(invoice);
                              setModal('receipt');
                            }}>
                              <LuPrinter className="size-3.5" /> Print Receipt
                            </button>
                            {canEdit ? (
                              <button type="button" className="btn btn-xs bg-default-100 flex items-center gap-1" onClick={() => openEditInvoice(invoice)}>
                                <LuPencil className="size-3.5" /> Edit
                              </button>
                            ) : null}
                            {canDelete ? (
                              <button type="button" className="btn btn-xs bg-danger/10 text-danger flex items-center gap-1" onClick={() => {
                                setDeleteTarget({ type: 'invoice', row: invoice });
                                setModalError('');
                                setModal('delete');
                              }}>
                                <LuTrash2 className="size-3.5" /> Delete
                              </button>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    )) : (
                      <tr><td colSpan={10}><EmptyState>{search || classroomFilter || statusFilter ? 'No invoices match these filters.' : 'No invoices yet. Create one or bulk generate for a classroom.'}</EmptyState></td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        ) : null}

        {activeTab === 'heads' ? (
          <section className="card">
            <div className="card-header flex flex-wrap items-center justify-between gap-3">
              <h2 className="card-title">Fee Heads (Structures)</h2>
              {canCreate ? (
                <button type="button" className="btn btn-sm bg-primary text-white flex items-center gap-1" onClick={openNewFeeHead}>
                  <LuPlus className="size-4" /> Add Fee Head
                </button>
              ) : null}
            </div>
            <div className="mx-5 mb-5 overflow-x-auto rounded-md border border-default-200">
              <table className="min-w-full divide-y divide-default-200">
                <thead className="bg-default-50 text-sm font-semibold text-default-800">
                  <tr>
                    {['Name', 'Default Amount', 'Classroom', 'Recurring', 'Status', 'Actions'].map(label => (
                      <th key={label} className="px-3.5 py-3 text-start">{label}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-default-200">
                  {feeHeads.length ? feeHeads.map(head => (
                    <tr key={head.id} className="text-sm text-default-800">
                      <td className="px-3.5 py-3 font-semibold">{head.name}</td>
                      <td className="px-3.5 py-3">{money(head.default_amount)}</td>
                      <td className="px-3.5 py-3">{head.classroom_name || 'All Classes'}</td>
                      <td className="px-3.5 py-3">{head.is_recurring ? 'Yes' : 'No'}</td>
                      <td className="px-3.5 py-3">
                        <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${head.is_active ? 'bg-success/10 text-success' : 'bg-default-200 text-default-600'}`}>
                          {head.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                      <td className="px-3.5 py-3">
                        <div className="flex gap-2">
                          {canEdit ? (
                            <button type="button" className="btn btn-xs bg-default-100 flex items-center gap-1" onClick={() => openEditFeeHead(head)}>
                              <LuPencil className="size-3.5" /> Edit
                            </button>
                          ) : null}
                          {canDelete ? (
                            <button type="button" className="btn btn-xs bg-danger/10 text-danger flex items-center gap-1" onClick={() => {
                              setDeleteTarget({ type: 'head', row: head });
                              setModalError('');
                              setModal('delete');
                            }}>
                              <LuTrash2 className="size-3.5" /> Delete
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  )) : (
                    <tr><td colSpan={6}><EmptyState>No fee heads configured yet.</EmptyState></td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        ) : null}

        {activeTab === 'history' ? (
          <section className="card">
            <div className="card-header flex items-center justify-between gap-3">
              <h2 className="card-title">Payment History</h2>
              <button type="button" className="btn btn-sm bg-default-100 flex items-center gap-1" onClick={loadPaymentHistory} disabled={isHistoryLoading}>
                <LuRefreshCw className={`size-4 ${isHistoryLoading ? 'animate-spin' : ''}`} /> Refresh
              </button>
            </div>
            <div className="mx-5 mb-5 overflow-x-auto rounded-md border border-default-200">
              <table className="min-w-full divide-y divide-default-200">
                <thead className="bg-default-50 text-sm font-semibold text-default-800">
                  <tr>
                    {['Date', 'Invoice No', 'Student', 'Amount', 'Method', 'Reference', 'Actions'].map(label => (
                      <th key={label} className="px-3.5 py-3 text-start">{label}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-default-200">
                  {isHistoryLoading ? (
                    <tr><td colSpan={7} className="px-4 py-8 text-center text-sm text-default-500">Loading payments…</td></tr>
                  ) : payments.length ? payments.map(payment => {
                    const invoice = invoiceForPayment(payment);
                    return (
                      <tr key={payment.id} className="whitespace-nowrap text-sm text-default-800">
                        <td className="px-3.5 py-3">{formatDate(payment.payment_date)}</td>
                        <td className="px-3.5 py-3 font-semibold">{invoice?.invoice_no || `#${relatedId(payment.invoice)}`}</td>
                        <td className="px-3.5 py-3">{invoice ? studentForInvoice(invoice) : '—'}</td>
                        <td className="px-3.5 py-3">{money(payment.amount)}</td>
                        <td className="px-3.5 py-3">{payment.payment_method}</td>
                        <td className="px-3.5 py-3">{payment.reference_no || '—'}</td>
                        <td className="px-3.5 py-3">
                          {canDelete ? (
                            <button type="button" className="btn btn-xs bg-danger/10 text-danger flex items-center gap-1" onClick={() => {
                              setDeleteTarget({ type: 'payment', row: payment });
                              setModalError('');
                              setModal('delete');
                            }}>
                              <LuTrash2 className="size-3.5" /> Delete
                            </button>
                          ) : '—'}
                        </td>
                      </tr>
                    );
                  }) : (
                    <tr><td colSpan={7}><EmptyState>No payments recorded yet.</EmptyState></td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        ) : null}
      </main>

      {modal === 'invoice' ? (
        <OverlayModal title={editing ? 'Edit Invoice' : 'New Invoice'} onClose={closeModal} wide>
          <form onSubmit={saveInvoice} className="space-y-4 p-5">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <label className="text-sm font-medium text-default-700">
                Student *
                <select className="form-input mt-1 w-full" required value={invoiceForm.student} onChange={event => setInvoiceForm(current => ({ ...current, student: event.target.value }))}>
                  <option value="">Select student</option>
                  {students.map(student => <option key={student.id} value={student.id}>{studentLabel(student)}{student.school_class_label ? ` — ${student.school_class_label}` : ''}</option>)}
                </select>
              </label>
              <label className="text-sm font-medium text-default-700">
                Fee Head (Optional)
                <select
                  className="form-input mt-1 w-full"
                  value={invoiceForm.fee_head}
                  onChange={event => {
                    const head = feeHeadForInvoice(event.target.value);
                    setInvoiceForm(current => ({
                      ...current,
                      fee_head: event.target.value,
                      amount: current.amount || head?.default_amount || '',
                    }));
                  }}
                >
                  <option value="">No fee head</option>
                  {feeHeads.map(head => <option key={head.id} value={head.id}>{head.name}{head.is_active ? '' : ' (Inactive)'}</option>)}
                </select>
              </label>
              <label className="text-sm font-medium text-default-700 md:col-span-2">
                Title *
                <input className="form-input mt-1 w-full" required maxLength={200} value={invoiceForm.title} onChange={event => setInvoiceForm(current => ({ ...current, title: event.target.value }))} />
              </label>
              <label className="text-sm font-medium text-default-700">
                Due Date *
                <input className="form-input mt-1 w-full" type="date" required value={invoiceForm.due_date} onChange={event => setInvoiceForm(current => ({ ...current, due_date: event.target.value }))} />
              </label>
              <label className="text-sm font-medium text-default-700">
                Amount (৳) *
                <input className="form-input mt-1 w-full" type="number" min="0" step="0.01" required value={invoiceForm.amount} onChange={event => setInvoiceForm(current => ({ ...current, amount: event.target.value }))} />
              </label>
              <label className="text-sm font-medium text-default-700">
                Discount (৳)
                <input className="form-input mt-1 w-full" type="number" min="0" step="0.01" value={invoiceForm.discount} onChange={event => setInvoiceForm(current => ({ ...current, discount: event.target.value }))} />
              </label>
            </div>
            {modalError ? <p className="text-sm text-danger" role="alert">{modalError}</p> : null}
            <div className="flex justify-end gap-2 border-t border-default-200 pt-4">
              <button type="button" className="btn bg-default-100" onClick={closeModal} disabled={isSaving}>Cancel</button>
              <button type="submit" className="btn bg-primary text-white" disabled={isSaving}>{isSaving ? 'Saving…' : editing ? 'Save Changes' : 'Create Invoice'}</button>
            </div>
          </form>
        </OverlayModal>
      ) : null}

      {modal === 'head' ? (
        <OverlayModal title={editing ? 'Edit Fee Head' : 'Add Fee Head'} onClose={closeModal}>
          <form onSubmit={saveFeeHead} className="space-y-4 p-5">
            <label className="block text-sm font-medium text-default-700">
              Name *
              <input className="form-input mt-1 w-full" required maxLength={160} value={headForm.name} onChange={event => setHeadForm(current => ({ ...current, name: event.target.value }))} />
            </label>
            <label className="block text-sm font-medium text-default-700">
              Default Amount (৳) *
              <input className="form-input mt-1 w-full" type="number" min="0" step="0.01" required value={headForm.default_amount} onChange={event => setHeadForm(current => ({ ...current, default_amount: event.target.value }))} />
            </label>
            <label className="block text-sm font-medium text-default-700">
              Classroom
              <select className="form-input mt-1 w-full" value={headForm.classroom} onChange={event => setHeadForm(current => ({ ...current, classroom: event.target.value }))}>
                <option value="">All Classes</option>
                {classrooms.map(classroom => <option key={classroom.id} value={classroom.id}>{classroom.name}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-2 text-sm text-default-700">
              <input type="checkbox" checked={headForm.is_recurring} onChange={event => setHeadForm(current => ({ ...current, is_recurring: event.target.checked }))} />
              Recurring fee
            </label>
            <label className="flex items-center gap-2 text-sm text-default-700">
              <input type="checkbox" checked={headForm.is_active} onChange={event => setHeadForm(current => ({ ...current, is_active: event.target.checked }))} />
              Active
            </label>
            {modalError ? <p className="text-sm text-danger" role="alert">{modalError}</p> : null}
            <div className="flex justify-end gap-2 border-t border-default-200 pt-4">
              <button type="button" className="btn bg-default-100" onClick={closeModal} disabled={isSaving}>Cancel</button>
              <button type="submit" className="btn bg-primary text-white" disabled={isSaving}>{isSaving ? 'Saving…' : editing ? 'Save Changes' : 'Create Fee Head'}</button>
            </div>
          </form>
        </OverlayModal>
      ) : null}

      {modal === 'bulk' ? (
        <OverlayModal title="Bulk Generate Invoices" onClose={closeModal}>
          <form onSubmit={generateInvoices} className="space-y-4 p-5">
            <label className="block text-sm font-medium text-default-700">
              Classroom *
              <select
                className="form-input mt-1 w-full"
                required
                value={bulkForm.classroom}
                onChange={event => setBulkForm(current => ({ ...current, classroom: event.target.value }))}
              >
                <option value="">Select classroom</option>
                {classrooms.map(classroom => <option key={classroom.id} value={classroom.id}>{classroom.name}</option>)}
              </select>
            </label>
            <label className="block text-sm font-medium text-default-700">
              Fee Head *
              <select
                className="form-input mt-1 w-full"
                required
                value={bulkForm.fee_head}
                onChange={event => {
                  const head = feeHeadForInvoice(event.target.value);
                  setBulkForm(current => ({
                    ...current,
                    fee_head: event.target.value,
                    classroom: head?.classroom ? String(relatedId(head.classroom)) : current.classroom,
                    title: current.title || head?.name || '',
                    amount: current.amount || head?.default_amount || '',
                  }));
                }}
              >
                <option value="">Select fee head</option>
                {feeHeads.filter(head => head.is_active).map(head => <option key={head.id} value={head.id}>{head.name} — {money(head.default_amount)}</option>)}
              </select>
            </label>
            <label className="block text-sm font-medium text-default-700">
              Title *
              <input className="form-input mt-1 w-full" required maxLength={200} value={bulkForm.title} onChange={event => setBulkForm(current => ({ ...current, title: event.target.value }))} />
            </label>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="text-sm font-medium text-default-700">
                Due Date *
                <input className="form-input mt-1 w-full" type="date" required value={bulkForm.due_date} onChange={event => setBulkForm(current => ({ ...current, due_date: event.target.value }))} />
              </label>
              <label className="text-sm font-medium text-default-700">
                Amount (৳) *
                <input className="form-input mt-1 w-full" type="number" min="0" step="0.01" required value={bulkForm.amount} onChange={event => setBulkForm(current => ({ ...current, amount: event.target.value }))} />
              </label>
            </div>
            <p className="text-xs text-default-500">Invoices are generated for active students enrolled in the selected classroom. Existing matching invoices are skipped.</p>
            {modalError ? <p className="text-sm text-danger" role="alert">{modalError}</p> : null}
            <div className="flex justify-end gap-2 border-t border-default-200 pt-4">
              <button type="button" className="btn bg-default-100" onClick={closeModal} disabled={isSaving}>Cancel</button>
              <button type="submit" className="btn bg-primary text-white" disabled={isSaving}>{isSaving ? 'Generating…' : 'Generate Invoices'}</button>
            </div>
          </form>
        </OverlayModal>
      ) : null}

      {modal === 'payment' && paymentTarget ? (
        <OverlayModal title={`Collect Payment — ${paymentTarget.invoice_no || `#${paymentTarget.id}`}`} onClose={closeModal}>
          <form onSubmit={submitPayment} className="space-y-4 p-5">
            <div className="rounded-md bg-default-50 p-3 text-sm">
              <p className="font-semibold text-default-800">{studentForInvoice(paymentTarget)} · {paymentTarget.title}</p>
              <p className="mt-1 text-default-500">Remaining due: <span className="font-semibold text-default-800">{money(invoiceDue(paymentTarget))}</span></p>
            </div>
            <label className="block text-sm font-medium text-default-700">
              Amount (৳) *
              <input className="form-input mt-1 w-full" type="number" min="0.01" max={invoiceDue(paymentTarget)} step="0.01" required value={paymentForm.amount} onChange={event => setPaymentForm(current => ({ ...current, amount: event.target.value }))} />
            </label>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="text-sm font-medium text-default-700">
                Payment Method *
                <select className="form-input mt-1 w-full" value={paymentForm.payment_method} onChange={event => setPaymentForm(current => ({ ...current, payment_method: event.target.value }))}>
                  {PAYMENT_METHODS.map(method => <option key={method} value={method}>{method}</option>)}
                </select>
              </label>
              <label className="text-sm font-medium text-default-700">
                Payment Date *
                <input className="form-input mt-1 w-full" type="date" required value={paymentForm.payment_date} onChange={event => setPaymentForm(current => ({ ...current, payment_date: event.target.value }))} />
              </label>
            </div>
            <label className="block text-sm font-medium text-default-700">
              Reference No
              <input className="form-input mt-1 w-full" maxLength={120} value={paymentForm.reference_no} onChange={event => setPaymentForm(current => ({ ...current, reference_no: event.target.value }))} />
            </label>
            <label className="block text-sm font-medium text-default-700">
              Note
              <textarea className="form-input mt-1 w-full" rows={3} value={paymentForm.note} onChange={event => setPaymentForm(current => ({ ...current, note: event.target.value }))} />
            </label>
            {modalError ? <p className="text-sm text-danger" role="alert">{modalError}</p> : null}
            <div className="flex justify-end gap-2 border-t border-default-200 pt-4">
              <button type="button" className="btn bg-default-100" onClick={closeModal} disabled={isSaving}>Cancel</button>
              <button type="submit" className="btn bg-primary text-white" disabled={isSaving}>{isSaving ? 'Saving…' : 'Record Payment'}</button>
            </div>
          </form>
        </OverlayModal>
      ) : null}

      {modal === 'delete' && deleteTarget ? (
        <OverlayModal title="Confirm Delete" onClose={closeModal}>
          <div className="space-y-4 p-5">
            <p className="text-sm text-default-700">
              Delete this {deleteTarget.type === 'head' ? 'fee head' : deleteTarget.type === 'payment' ? 'payment record' : 'invoice'}?
              {deleteTarget.type === 'payment' ? ' The invoice balance will be recalculated.' : ''}
            </p>
            {modalError ? <p className="text-sm text-danger" role="alert">{modalError}</p> : null}
            <div className="flex justify-end gap-2 border-t border-default-200 pt-4">
              <button type="button" className="btn bg-default-100" onClick={closeModal} disabled={isDeleting}>Cancel</button>
              <button type="button" className="btn bg-danger text-white" onClick={confirmDelete} disabled={isDeleting}>{isDeleting ? 'Deleting…' : 'Delete'}</button>
            </div>
          </div>
        </OverlayModal>
      ) : null}

      {modal === 'receipt' && receiptTarget ? (
        <OverlayModal title="Fee Receipt" onClose={closeModal}>
          <div id="fee-receipt-print" className="space-y-4 p-6">
            <div className="border-b border-default-200 pb-4 text-center">
              <h2 className="text-xl font-bold text-default-900">{schoolName}</h2>
              <p className="mt-1 text-sm text-default-500">Student Fee Receipt</p>
            </div>
            <div className="grid grid-cols-2 gap-3 text-sm">
              <p><span className="text-default-500">Invoice No:</span> <strong>{receiptTarget.invoice_no || `#${receiptTarget.id}`}</strong></p>
              <p><span className="text-default-500">Student:</span> <strong>{studentForInvoice(receiptTarget)}</strong></p>
              <p className="col-span-2"><span className="text-default-500">Fee Title:</span> <strong>{receiptTarget.title}</strong></p>
            </div>
            <div className="overflow-hidden rounded-md border border-default-200 text-sm">
              {[
                ['Amount', receiptTarget.amount],
                ['Discount', receiptTarget.discount],
                ['Paid', receiptTarget.paid_amount],
                ['Due', invoiceDue(receiptTarget)],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between border-b border-default-200 px-3 py-2 last:border-0">
                  <span>{label}</span><strong>{money(value)}</strong>
                </div>
              ))}
            </div>
            <div className="flex items-center justify-between text-sm">
              <span className="text-default-500">Status</span>
              <StatusBadge status={receiptTarget.status} />
            </div>
            <div className="flex justify-end gap-2 border-t border-default-200 pt-4 print:hidden">
              <button type="button" className="btn bg-default-100" onClick={closeModal}>Close</button>
              <button type="button" className="btn bg-primary text-white flex items-center gap-1" onClick={printReceipt}>
                <LuPrinter className="size-4" /> Print
              </button>
            </div>
          </div>
        </OverlayModal>
      ) : null}
    </>
  );
};

export default PortalFeeManagement;
