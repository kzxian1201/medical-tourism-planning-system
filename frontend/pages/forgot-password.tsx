// frontend/pages/forgot-password.tsx
import React, { useState, useContext, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { SessionContext } from '../contexts/SessionContext';
import AuthLayout from '../components/layouts/AuthLayout';
import InputField from '../components/ui/InputField';
import Button from '../components/ui/Button';
import { Notice } from '../components/ui/Notice';
import LoadingSpinner from '../components/ui/LoadingSpinner';

const ForgotPasswordPage: React.FC = () => {
  const { sendPasswordResetEmail, authReady, userId } = useContext(SessionContext) as any;
  const router = useRouter();

  const [email, setEmail] = useState<string>('');
  const [error, setError] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [successMessage, setSuccessMessage] = useState<string>('');

  useEffect(() => {
    if (authReady && userId) {
      router.push('/');
    }
  }, [authReady, userId, router]);

  const handleSubmit = async (e: React.SyntheticEvent) => {
    e.preventDefault();
    setError('');
    setSuccessMessage('');
    setLoading(true);

    if (!email) {
      setError('Enter the email address you use to log in.');
      setLoading(false);
      return;
    }

    try {
      const result = await sendPasswordResetEmail(email);

      if (result.success) {
        setSuccessMessage("If there's an account for that email, we've sent a reset link. Check your inbox and spam folder.");
      } else {
        setError(result.error || "We couldn't send the reset email. Please try again.");
      }
    } catch (err: any) {
      console.error("Forgot password error:", err);
      setError('Something went wrong. Please try again in a moment.');
    } finally {
      setLoading(false);
    }
  };

  if (!authReady || (authReady && userId)) {
    return (
      <AuthLayout>
        <LoadingSpinner messageType="auth" />
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <h1 className="text-h1 font-semibold text-gw-ink">Reset your password</h1>
      <p className="mt-2 text-body text-gw-ink-soft">Enter your email and we&apos;ll send you a reset link.</p>

      {error && <Notice tone="block" role="alert" className="mt-6">{error}</Notice>}
      {successMessage && <Notice tone="pass" role="status" className="mt-6">{successMessage}</Notice>}

      <form onSubmit={handleSubmit} noValidate className="mt-8">
        <InputField
          label="Email address"
          type="email"
          name="email"
          value={email}
          onChange={(e: React.ChangeEvent<HTMLInputElement>) => setEmail(e.target.value)}
          placeholder="name@example.com"
          autoComplete="email"
          spellCheck={false}
        />
        <Button type="submit" fullWidth loading={loading}>
          Send reset link
        </Button>
      </form>

      <p className="mt-8 border-t border-gw-stone pt-5 text-center text-body-s text-gw-ink-soft">
        Remember your password?{' '}
        <Link href="/login" className="font-semibold text-gw-rain underline-offset-4 hover:underline">Log in</Link>
      </p>
    </AuthLayout>
  );
};

export default ForgotPasswordPage;
