import React, { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { api } from '../services/api';
import { useAuthStore } from '../store/useAuthStore';
import Modal from './Modal';
import Button from './Button';
import toast from 'react-hot-toast';

const IDLE_TIMEOUT_MS = 30 * 60 * 1000;
const WARNING_MS = 60 * 1000;
const ACTIVITY_EVENTS = ['click', 'keydown', 'mousemove', 'scroll', 'touchstart'];

export default function IdleTimeout() {
  const location = useLocation();
  const logout = useAuthStore((state) => state.logout);
  const lastActivity = useRef(Date.now());
  const [now, setNow] = useState(Date.now());
  const [endingSession, setEndingSession] = useState(false);
  const isProtectedWorkPage =
    location.pathname === '/admin' || location.pathname === '/attendance-kiosk';

  useEffect(() => {
    if (!isProtectedWorkPage) return undefined;
    const markActivity = () => {
      lastActivity.current = Date.now();
    };
    ACTIVITY_EVENTS.forEach((eventName) => {
      window.addEventListener(eventName, markActivity, { passive: true });
    });
    const interval = window.setInterval(() => setNow(Date.now()), 1000);
    return () => {
      ACTIVITY_EVENTS.forEach((eventName) => {
        window.removeEventListener(eventName, markActivity);
      });
      window.clearInterval(interval);
    };
  }, [isProtectedWorkPage]);

  const idleFor = now - lastActivity.current;
  const showWarning = isProtectedWorkPage && idleFor >= IDLE_TIMEOUT_MS - WARNING_MS;

  useEffect(() => {
    if (!showWarning || endingSession || idleFor < IDLE_TIMEOUT_MS) return undefined;
    setEndingSession(true);
    api.post('/api/v1/auth/logout', undefined, { headers: { 'X-Requested-With': 'playgov' } })
      .catch(() => toast.error('The server session could not be revoked; this device will still be signed out.'))
      .finally(() => {
        logout();
        setEndingSession(false);
        toast.error('You were signed out after 30 minutes of inactivity.');
      });
    return undefined;
  }, [endingSession, idleFor, logout, showWarning]);

  if (!showWarning || endingSession) return null;
  const secondsRemaining = Math.max(0, Math.ceil((IDLE_TIMEOUT_MS - idleFor) / 1000));

  return (
    <Modal
      isOpen
      onClose={() => {
        lastActivity.current = Date.now();
        setNow(Date.now());
      }}
      title="Still working?"
      maxWidth="max-w-md"
    >
      <p className="text-sm text-slate-600">
        You will be signed out in {secondsRemaining} seconds because this page has been idle.
      </p>
      <Button
        className="w-full mt-5"
        onClick={() => {
          lastActivity.current = Date.now();
          setNow(Date.now());
        }}
      >
        Continue working
      </Button>
    </Modal>
  );
}
