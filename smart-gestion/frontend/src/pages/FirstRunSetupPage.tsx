import React, { useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { requestJson, setStoredToken } from '../lib/api';
import type { TokenResponse, UserProfile } from '../types';

interface Props {
  onSetupComplete: (user: UserProfile) => void;
}

export const FirstRunSetupPage: React.FC<Props> = ({ onSetupComplete }) => {
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('admin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    if (password.length < 8) {
      setError('Password must be at least 8 characters.');
      return;
    }
    if (password !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await requestJson<TokenResponse>('/auth/setup-admin', {
        method: 'POST',
        body: JSON.stringify({ full_name: fullName, username, email, password }),
      });
      setStoredToken(res.access_token);
      onSetupComplete(res.user);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Setup failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4" style={{ backgroundColor: 'var(--sg-bg)' }}>
      <form onSubmit={submit} className="sg-card w-full max-w-md p-6 space-y-4" id="first-run-setup-form">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-6 h-6" style={{ color: 'var(--sg-brand)' }} />
          <h1 className="text-lg font-extrabold">SMART GESTION — Initial Administrator Setup</h1>
        </div>
        <p className="text-xs" style={{ color: 'var(--sg-text-muted)' }}>
          Create your unique Super Administrator account to initialize this installation.
        </p>
        {error && <div className="text-xs font-bold" style={{ color: '#dc2626' }}>{error}</div>}
        <input required className="sg-input" placeholder="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
        <input required className="sg-input" placeholder="Username" value={username} onChange={(e) => setUsername(e.target.value)} />
        <input required type="email" className="sg-input" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <input required type="password" minLength={8} className="sg-input" placeholder="Unique Password (min 8 chars)" value={password} onChange={(e) => setPassword(e.target.value)} />
        <input required type="password" minLength={8} className="sg-input" placeholder="Confirm Password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        <button type="submit" disabled={busy} className="sg-btn-primary w-full cursor-pointer">
          Create Administrator & Launch
        </button>
      </form>
    </div>
  );
};
