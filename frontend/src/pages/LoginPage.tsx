import { useMutation } from '@tanstack/react-query';
import { type SubmitEvent, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';

import { useAuth } from '@/auth/AuthContext';
import { Field, FormError, SubmitButton } from '@/components/form';
import { AuthCard } from '@/features/auth/AuthCard';

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/';
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const mutation = useMutation({
    mutationFn: login,
    onSuccess: () => {
      void navigate(from, { replace: true });
    },
  });

  function onSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    mutation.mutate({ email, password });
  }

  return (
    <AuthCard title="Sign in">
      <form className="space-y-4" onSubmit={onSubmit}>
        <Field
          label="Email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => {
            setEmail(e.target.value);
          }}
        />
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => {
            setPassword(e.target.value);
          }}
        />
        <FormError error={mutation.error} />
        <SubmitButton busy={mutation.isPending}>Sign in</SubmitButton>
      </form>
      <p className="mt-6 text-sm text-stone-600">
        New here?{' '}
        <Link to="/register" className="text-amber-700 underline">
          Create an account
        </Link>
      </p>
    </AuthCard>
  );
}
