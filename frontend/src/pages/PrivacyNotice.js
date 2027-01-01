import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import { api } from '../services/api';
import { useAuthStore } from '../store/useAuthStore';
import Button from '../components/Button';
import Card from '../components/Card';
import Modal from '../components/Modal';

export default function PrivacyNotice() {
  const navigate = useNavigate();
  const { isAuthenticated, logout } = useAuthStore();
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const exportData = async () => {
    setBusy(true);
    try {
      const data = await api.get('/api/v1/auth/me/export');
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {
        type: 'application/json',
      }));
      const link = document.createElement('a');
      link.href = url;
      link.download = 'playgov-data-export.json';
      link.click();
      URL.revokeObjectURL(url);
      toast.success('Your data export is ready.');
    } catch (error) {
      toast.error(error.message || 'Could not export your data.');
    } finally {
      setBusy(false);
    }
  };

  const deleteAccount = async () => {
    setBusy(true);
    try {
      await api.delete('/api/v1/auth/me');
      logout();
      toast.success('Your account and personal data were deleted.');
      navigate('/', { replace: true });
    } catch (error) {
      toast.error(error.message || 'Could not delete your account.');
    } finally {
      setBusy(false);
      setDeleteDialogOpen(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-10">
      <Card title="Privacy notice" subtitle="What PlayGov stores and how it is used">
        <div className="space-y-5 text-sm leading-6 text-slate-700">
          <p>
            PlayGov uses your account details to process sport applications, membership payments,
            and attendance at the selected municipal sports complex.
          </p>
          <ul className="list-disc space-y-2 pl-5">
            <li>Your name and email are used to manage your account and registrations.</li>
            <li>Your doctor&apos;s certificate is stored privately and is available only to you, your complex manager, and authorized super admins.</li>
            <li>
              If you explicitly opt in to face attendance, an encrypted face reference and the consent time are stored.
              The original enrollment photo is processed and discarded.
            </li>
            <li>Payment references and attendance records are kept to administer membership and facility entry.</li>
            <li>Rejected or expired registration letters are scheduled for deletion after 180 days.</li>
          </ul>
          <p>
            Face matching is optional, can be spoofed, and is not proof of identity or liveness. You can withdraw
            consent and delete the stored face reference from your attendance page. Payment processing is provided
            by Razorpay when enabled.
          </p>
          <p>
            You may export your account data or delete your account below. Account deletion removes your
            registrations, attendance records, stored letters, face reference, and active sessions.
          </p>
          {isAuthenticated ? (
            <div className="flex flex-wrap gap-3 border-t border-slate-200 pt-5">
              <Button variant="secondary" disabled={busy} onClick={exportData}>
                Export my data
              </Button>
              <Button
                variant="danger"
                disabled={busy}
                onClick={() => setDeleteDialogOpen(true)}
              >
                Delete my account
              </Button>
            </div>
          ) : (
            <p className="border-t border-slate-200 pt-5">
              <Link to="/login" className="font-semibold text-blue-700 underline">Sign in</Link>
              {' '}to export or delete your account data.
            </p>
          )}
        </div>
      </Card>
      <Modal
        isOpen={deleteDialogOpen}
        onClose={() => setDeleteDialogOpen(false)}
        title="Delete your account?"
        maxWidth="max-w-lg"
      >
        <p className="text-sm text-slate-600">
          This permanently removes your registrations, attendance, uploaded letters, face reference, and sessions.
          This action cannot be undone.
        </p>
        <div className="mt-6 flex justify-end gap-3">
          <Button variant="secondary" disabled={busy} onClick={() => setDeleteDialogOpen(false)}>
            Cancel
          </Button>
          <Button variant="danger" loading={busy} disabled={busy} onClick={deleteAccount}>
            Permanently delete
          </Button>
        </div>
      </Modal>
    </div>
  );
}
