export const inputClass = 'w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm';
export const buttonClass = 'rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50';
export const todayMonth = () => new Date().toISOString().slice(0, 7);
export const localDate = (value) => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`;
export const defaultDateFrom = () => `${localDate(new Date()).slice(0, 7)}-01`;
export const defaultDateTo = () => localDate(new Date());
export const formatDate = (value) => value ? new Date(value).toLocaleDateString('en-IN') : '—';

export function PageTitle({ title, subtitle, action }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}
