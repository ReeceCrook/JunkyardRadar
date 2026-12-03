import { useMutation } from '@tanstack/react-query';
import { type SubmitEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router';

import { useAuth } from '@/auth/AuthContext';
import { Field, FormError, SubmitButton } from '@/components/form';
import { AuthCard } from '@/features/auth/AuthCard';

const MIN_PASSWORD_LENGTH = 10; // mirrors the backend rule; the server still validates

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');

  const mutation = useMutation({
    mutationFn: register,
    onSuccess: () => {
      void navigate('/onboarding', { replace: true });
    },
  });

  function onSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    mutation.mutate({ email, password, display_name: displayName.trim() || null });
  }

  return (
    <AuthCard title="Create an account">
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
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD_LENGTH}
          hint={`At least ${MIN_PASSWORD_LENGTH} characters. A short phrase works well.`}
          value={password}
          onChange={(e) => {
            setPassword(e.target.value);
          }}
        />
        <Field
          label="Display name (optional)"
          autoComplete="nickname"
          maxLength={80}
          value={displayName}
          onChange={(e) => {
            setDisplayName(e.target.value);
          }}
        />
        <FormError error={mutation.error} />
        <SubmitButton busy={mutation.isPending}>Create account</SubmitButton>
      </form>
      <p className="mt-6 text-sm text-stone-600">
        Already have an account?{' '}
        <Link to="/login" className="text-amber-700 underline">
          Sign in
        </Link>
      </p>
    </AuthCard>
  );
}
