import React from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../services/api';
import Button from '../components/Button';
import { ArrowLeft, Printer, Trophy } from 'lucide-react';

export default function Receipt() {
  const { registrationId } = useParams();
  const navigate = useNavigate();

  const { data: receipt, isLoading, error } = useQuery({
    queryKey: ['receipt', registrationId],
    queryFn: () => api.get(`/api/v1/registrations/${registrationId}/receipt`),
    enabled: Boolean(registrationId),
  });

  if (isLoading) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-12 text-center text-sm text-slate-500">
        Loading payment receipt...
      </div>
    );
  }

  if (error || !receipt) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-12 space-y-4">
        <div className="p-4 rounded-xl border border-rose-200 bg-rose-50 text-rose-800 text-sm">
          {error?.message || 'Receipt not found.'}
        </div>
        <Button variant="secondary" onClick={() => navigate(-1)}>
          <ArrowLeft className="w-4 h-4 mr-1.5" /> Back
        </Button>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex items-center justify-between print:hidden">
        <Button variant="secondary" size="sm" onClick={() => navigate(-1)}>
          <ArrowLeft className="w-4 h-4 mr-1.5" /> Back
        </Button>
        <Button variant="primary" size="sm" onClick={() => window.print()}>
          <Printer className="w-4 h-4 mr-1.5" /> Print Receipt
        </Button>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-6 sm:p-8 shadow-sm space-y-6">
        <div className="flex items-start justify-between border-b border-slate-200 pb-5">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center">
              <Trophy className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-xl font-extrabold text-slate-900">PlayGov Payment Receipt</h1>
              <p className="text-xs text-slate-500">Ahmedabad Municipal Corporation Sports Authority</p>
            </div>
          </div>
          <div className="text-right">
            <p className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold">Receipt No</p>
            <p className="text-sm font-bold text-slate-900">{receipt.receipt_number}</p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div>
            <p className="text-xs text-slate-400 uppercase font-semibold">Member Name</p>
            <p className="font-bold text-slate-900 mt-0.5">{receipt.citizen_name}</p>
            <p className="text-xs text-slate-500">{receipt.citizen_email}</p>
          </div>
          <div>
            <p className="text-xs text-slate-400 uppercase font-semibold">Payment Date</p>
            <p className="font-bold text-slate-900 mt-0.5">
              {new Date(receipt.paid_at).toLocaleString('en-IN')}
            </p>
            {receipt.payment_reference && (
              <p className="text-xs text-slate-500">Ref: {receipt.payment_reference}</p>
            )}
          </div>
          <div>
            <p className="text-xs text-slate-400 uppercase font-semibold">Sports Complex</p>
            <p className="font-bold text-slate-900 mt-0.5">{receipt.complex_name}</p>
          </div>
          <div>
            <p className="text-xs text-slate-400 uppercase font-semibold">Sport</p>
            <p className="font-bold text-slate-900 mt-0.5">{receipt.sport_name}</p>
          </div>
          <div>
            <p className="text-xs text-slate-400 uppercase font-semibold">Valid From</p>
            <p className="font-semibold text-slate-800 mt-0.5">
              {new Date(receipt.valid_from).toLocaleDateString('en-IN')}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-400 uppercase font-semibold">Valid Until</p>
            <p className="font-semibold text-slate-800 mt-0.5">
              {new Date(receipt.valid_until).toLocaleDateString('en-IN')}
            </p>
          </div>
        </div>

        <div className="border-t border-slate-200 pt-5 flex items-center justify-between">
          <span className="text-sm font-semibold text-slate-600">Total Amount Paid</span>
          <span className="text-2xl font-extrabold text-emerald-700">
            ₹{Number(receipt.amount_paid).toLocaleString('en-IN')}
          </span>
        </div>

        <p className="text-[11px] text-slate-400 text-center pt-2 border-t border-slate-100">
          Fees are non-refundable. Membership is valid for one calendar month at the assigned complex.
        </p>
      </div>
    </div>
  );
}
