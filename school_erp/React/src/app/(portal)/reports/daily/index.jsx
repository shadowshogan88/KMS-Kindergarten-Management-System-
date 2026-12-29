import { useEffect, useMemo, useState } from 'react';
import { LuPlus, LuRefreshCcw, LuSearch, LuTrash2 } from 'react-icons/lu';

import PageBreadcrumb from '@/components/PageBreadcrumb';
import PageMeta from '@/components/PageMeta';
import { apiJson } from '@/utils/api';
import { authStorage } from '@/utils/auth';
import { canPortal } from '@/utils/portalPermissions';
import { openOverlay, closeOverlay } from '@/utils/overlay';

const closeModal = () => closeOverlay('#daily-report-edit-modal');

const PortalDailyReports = () => {
  if (!authStorage.getAccess()) return null;

  const [user, setUser] = useState(() => authStorage.getUser());
  useEffect(() => {
    const onUserUpdated = () => setUser(authStorage.getUser());
    window.addEventListener('kms_user_updated', onUserUpdated);
    return () => window.removeEventListener('kms_user_updated', onUserUpdated);
  }, []);

  const userRole = String(user?.role || '').toUpperCase();
  const isAdmin = userRole === 'ADMIN' || Boolean(user?.is_superuser);
  const isTeacher = userRole === 'TEACHER';

  const canView = useMemo(() => canPortal('/portal/daily-reports', 'view') || isAdmin || isTeacher || userRole === 'PARENT' || userRole === 'STUDENT', [userRole, isAdmin, isTeacher]);
  const canCreate = useMemo(() => isAdmin || isTeacher, [isAdmin, isTeacher]);
  const canEdit = useMemo(() => isAdmin || isTeacher, [isAdmin, isTeacher]);
  const canDelete = useMemo(() => isAdmin, [isAdmin]);

  const [items, setItems] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [flash, setFlash] = useState('');

  const [q, setQ] = useState('');
  const [classrooms, setClassrooms] = useState([]);
  const [classroom, setClassroom] = useState('');
  const [students, setStudents] = useState([]);
  const [student, setStudent] = useState('');
  const getStudentLabel = s => s.full_name || s.name || `${s.first_name || ''} ${s.last_name || ''}`.trim() || `Student #${s.id}`;

  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({
    classroom: '',
    student: '',
    date: new Date().toISOString().split('T')[0],
    food: '',
    sleep: '',
    mood: 'OKAY',
    learning: '',
    teacher_notes: '',
  });
  const loadDropdowns = async () => {
    try {
      const [classRes, studentRes] = await Promise.all([
        apiJson('/classrooms/').catch(() => []),
        apiJson('/students/').catch(() => []),
      ]);
      setClassrooms(Array.isArray(classRes?.results) ? classRes.results : Array.isArray(classRes) ? classRes : []);
      setStudents(Array.isArray(studentRes?.results) ? studentRes.results : Array.isArray(studentRes) ? studentRes : []);
    } catch {}
  };

  useEffect(() => { loadDropdowns(); }, []);

  const load = async () => {
    setIsLoading(true);
    setError('');
    try {
      const qs = new URLSearchParams();
      qs.set('page', '1');
      if (q.trim()) qs.set('q', q.trim());
      if (classroom) qs.set('classroom', classroom);
      if (student) qs.set('student', student);
      const data = await apiJson(`/daily-reports/?${qs.toString()}`);
      setItems(Array.isArray(data?.results) ? data.results : Array.isArray(data) ? data : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load daily reports.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  useEffect(() => {
    if (!flash) return;
    const t = setTimeout(() => setFlash(''), 5000);
    return () => clearTimeout(t);
  }, [flash]);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const openCreate = () => {
    setEditing(null);
    setForm({
      classroom: classroom || classrooms[0]?.id || '',
      student: student || students[0]?.id || '',
      date: new Date().toISOString().split('T')[0],
      food: '',
      sleep: '',
      mood: 'OKAY',
      learning: '',
      teacher_notes: '',
    });
    requestAnimationFrame(() => openOverlay('#daily-report-edit-modal'));
  };

  const openEdit = it => {
    setEditing(it);
    setForm({
      classroom: it?.classroom ? String(it.classroom) : '',
      student: it?.student ? String(it.student) : '',
      date: it?.date || new Date().toISOString().split('T')[0],
      food: it?.food || '',
      sleep: it?.sleep || '',
      mood: it?.mood || 'OKAY',
      learning: it?.learning || '',
      teacher_notes: it?.teacher_notes || '',
    });
    requestAnimationFrame(() => openOverlay('#daily-report-edit-modal'));
  };

  const submit = async () => {
    setError('');
    const isEdit = Boolean(editing?.id);
    if (isEdit && !canEdit) return setError('No permission to edit.');
    if (!isEdit && !canCreate) return setError('No permission to create.');
    if (!form.classroom) return setError('Classroom is required.');
    if (!form.student) return setError('Student is required.');
    if (!form.date) return setError('Date is required.');

    setIsSubmitting(true);
    try {
      const payload = {
        classroom: Number(form.classroom),
        student: Number(form.student),
        date: form.date,
        food: form.food,
        sleep: form.sleep,
        mood: form.mood,
        learning: form.learning,
        teacher_notes: form.teacher_notes,
      };
      if (isEdit) {
        const updated = await apiJson(`/daily-reports/${editing.id}/`, { method: 'PATCH', body: payload });
        setItems(prev => prev.map(x => (x.id === updated.id ? updated : x)));
        setFlash('Daily activity report updated.');
      } else {
        const created = await apiJson('/daily-reports/', { method: 'POST', body: payload });
        setItems(prev => [created, ...(Array.isArray(prev) ? prev : [])]);
        setFlash('Daily activity report created.');
      }
      closeModal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save daily report.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const remove = async it => {
    if (!it?.id) return;
    if (!canDelete) return setFlash('No permission to delete.');
    if (!confirm('Delete this daily report?')) return;
    try {
      await apiJson(`/daily-reports/${it.id}/`, { method: 'DELETE' });
      setItems(prev => prev.filter(x => x.id !== it.id));
      setFlash('Daily report deleted.');
    } catch (e) {
      setFlash(e instanceof Error ? e.message : 'Failed to delete.');
    }
  };

  if (!canView) return <div className="p-5 text-sm text-danger">You do not have permission to view daily reports.</div>;

  return (
    <div className="p-6 space-y-6">
      <PageMeta title="Daily Activity Reports" />
      <PageBreadcrumb title="Daily Activity Reports" subName="Reports" />
      {flash && (
        <div className="p-4 rounded-lg bg-success/10 text-success text-sm font-medium">
          {flash}
        </div>
      )}

      {error && (
        <div className="p-4 rounded-lg bg-danger/10 text-danger text-sm font-medium">
          {error}
        </div>
      )}
      <div className="card p-5 space-y-4">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3 flex-1">
            <div className="relative flex-1 min-w-[200px] max-w-sm">
              <LuSearch className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground w-4 h-4" />
              <input
                type="text"
                value={q}
                onChange={e => setQ(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && load()}
                placeholder="Search daily reports..."
                className="input pl-9 w-full"
              />
            </div>
            <select
              value={classroom}
              onChange={e => setClassroom(e.target.value)}
              className="select w-auto min-w-[150px]"
            >
              <option value="">All Classrooms</option>
              {classrooms.map(c => (
                <option key={c.id} value={c.id}>{c.name || `Class #${c.id}`}</option>
              ))}
            </select>
            <select
              value={student}
              onChange={e => setStudent(e.target.value)}
              className="select w-auto min-w-[150px]"
            >
              <option value="">All Students</option>
              {students.map(s => (
                <option key={s.id} value={s.id}>{getStudentLabel(s)}</option>
              ))}
            </select>
            <button type="button" onClick={load} className="btn btn-secondary">
              <LuRefreshCcw className="w-4 h-4 mr-1.5" /> Refresh
            </button>
          </div>

          {canCreate && (
            <button type="button" onClick={openCreate} className="btn btn-sm bg-primary text-white whitespace-nowrap shrink-0">
              <LuPlus className="w-4 h-4 mr-1.5" /> New Report
            </button>
          )}
        </div>



        {isLoading ? (
          <div className="py-12 text-center text-sm text-muted-foreground">Loading daily reports...</div>
        ) : items.length === 0 ? (
          <div className="py-12 text-center text-sm text-muted-foreground">No daily reports found.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="table w-full text-left">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Student</th>
                  <th>Classroom</th>
                  <th>Mood</th>
                  <th>Food</th>
                  <th>Sleep</th>
                  <th className="text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map(it => (
                  <tr key={it.id} className="border-b border-border/50 hover:bg-muted/30">
                    <td className="font-medium">{it.date}</td>
                    <td>{it.student_name || `Student #${it.student}`}</td>
                    <td>{it.classroom_name || `Class #${it.classroom}`}</td>
                    <td>
                      <span className={`px-2 py-0.5 rounded text-xs font-semibold ${
                        it.mood === 'HAPPY' ? 'bg-success/10 text-success' :
                        it.mood === 'OKAY' ? 'bg-info/10 text-info' :
                        it.mood === 'SAD' ? 'bg-warning/10 text-warning' :
                        'bg-danger/10 text-danger'
                      }`}>
                        {it.mood}
                      </span>
                    </td>
                    <td className="max-w-xs truncate">{it.food || '—'}</td>
                    <td className="max-w-xs truncate">{it.sleep || '—'}</td>
                    <td className="text-right space-x-2">
                      {canEdit && (
                        <button type="button" onClick={() => openEdit(it)} className="btn btn-sm btn-ghost">
                          Edit
                        </button>
                      )}
                      {canDelete && (
                        <button type="button" onClick={() => remove(it)} className="btn btn-sm btn-ghost text-danger">
                          <LuTrash2 className="w-4 h-4" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Edit/Create Modal Overlay */}
      <div id="daily-report-edit-modal" className="modal-overlay hidden fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
        <div className="card bg-background w-full max-w-lg p-6 space-y-4 shadow-xl">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold">{editing ? 'Edit Daily Report' : 'New Daily Report'}</h3>
            <button type="button" onClick={closeModal} className="text-muted-foreground hover:text-foreground">✕</button>
          </div>

          <div className="space-y-4 max-h-[70vh] overflow-y-auto pr-1">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium mb-1">Classroom *</label>
                <select
                  value={form.classroom}
                  onChange={e => setForm(f => ({ ...f, classroom: e.target.value }))}
                  className="select w-full"
                >
                  <option value="">Select Classroom</option>
                  {classrooms.map(c => (
                    <option key={c.id} value={c.id}>{c.name || `Class #${c.id}`}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium mb-1">Student *</label>
                <select
                  value={form.student}
                  onChange={e => setForm(f => ({ ...f, student: e.target.value }))}
                  className="select w-full"
                >
                  <option value="">Select Student</option>
                  {students.map(s => (
                    <option key={s.id} value={s.id}>{getStudentLabel(s)}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium mb-1">Date *</label>
                <input
                  type="date"
                  value={form.date}
                  onChange={e => setForm(f => ({ ...f, date: e.target.value }))}
                  className="input w-full"
                />
              </div>

              <div>
                <label className="block text-xs font-medium mb-1">Mood *</label>
                <select
                  value={form.mood}
                  onChange={e => setForm(f => ({ ...f, mood: e.target.value }))}
                  className="select w-full"
                >
                  <option value="HAPPY">Happy</option>
                  <option value="OKAY">Okay</option>
                  <option value="SAD">Sad</option>
                  <option value="SICK">Sick</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Food / Meals</label>
              <textarea
                value={form.food}
                onChange={e => setForm(f => ({ ...f, food: e.target.value }))}
                rows={2}
                placeholder="What did they eat today?"
                className="input w-full"
              />
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Sleep / Nap</label>
              <textarea
                value={form.sleep}
                onChange={e => setForm(f => ({ ...f, sleep: e.target.value }))}
                rows={2}
                placeholder="Nap duration / sleep quality..."
                className="input w-full"
              />
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Learning Activities</label>
              <textarea
                value={form.learning}
                onChange={e => setForm(f => ({ ...f, learning: e.target.value }))}
                rows={2}
                placeholder="Activities, lessons, projects..."
                className="input w-full"
              />
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Teacher Notes</label>
              <textarea
                value={form.teacher_notes}
                onChange={e => setForm(f => ({ ...f, teacher_notes: e.target.value }))}
                rows={2}
                placeholder="Additional notes for parents..."
                className="input w-full"
              />
            </div>
          </div>

          <div className="flex items-center justify-end gap-3 pt-2 border-t border-border/50">
            <button type="button" onClick={closeModal} className="btn btn-secondary">Cancel</button>
            <button type="button" onClick={submit} disabled={isSubmitting} className="btn btn-primary">
              {isSubmitting ? 'Saving...' : editing ? 'Update Report' : 'Create Report'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default PortalDailyReports;
