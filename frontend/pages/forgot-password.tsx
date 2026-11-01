// frontend/pages/forgot-password.tsx
import React, { useState, useContext, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { SessionContext } from '../contexts/SessionContext';
import AuthLayout from '../components/layouts/AuthLayout';
import InputField from '../components/ui/InputField';
import LiquidGlassButton from '../components/ui/LiquidGlassButton';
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
      setError('Please enter your email address to reset your password!');
      setLoading(false);
      return;
    }

    try {
      const result = await sendPasswordResetEmail(email);

      if (result.success) {
        setSuccessMessage('A password reset link has been sent to your email address.');
      } else {
        setError(result.error || 'Failed to send password reset email.');
      }
    } catch (err: any) {
      console.error("Forgot password error:", err);
      setError('An unexpected error occurred.');
    } finally {
      setLoading(false);
    }
  };

  if (!authReady || (authReady && userId)) {
    return (
      <AuthLayout>
        <div className="flex justify-center items-center h-full">
            <LoadingSpinner messageType="auth" />
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <div className="w-full max-w-md mx-auto animate-in fade-in zoom-in-95 duration-500">
        <div className="bg-gray-800 bg-opacity-40 backdrop-filter backdrop-blur-xl rounded-2xl border border-gray-700 shadow-2xl overflow-hidden relative">
          <div className="p-8 sm:p-10">
            <h1 className="text-3xl font-extrabold text-white text-center">Reset Password</h1>
            <p className="text-lg text-gray-400 mt-2 mb-8 text-center">
              Enter your email and we&apos;ll send you a reset link.
            </p>

            {error && <p className="text-red-400 text-center mb-4">{error}</p>}
            {successMessage && <p className="text-green-400 text-center mb-4">{successMessage}</p>}
            {loading && <LoadingSpinner messageType="auth" />}

            {!loading && (
              <form onSubmit={handleSubmit} className="w-full space-y-4">
                <InputField
                  label="Email Address"
                  type="email"
                  name="email"
                  value={email}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setEmail(e.target.value)}
                  placeholder="your-email@example.com"
                />
                <LiquidGlassButton type="submit" className="w-full" disabled={loading}>
                  Send Reset Link
                </LiquidGlassButton>
              </form>
            )}

            <div className="border-t border-gray-600/40 mt-8 pt-4 text-center text-gray-300">
              Remember your password?{' '}
              <Link href="/login" className="text-primary hover:text-primary-light transition-colors">
                Log In
              </Link>
            </div>
          </div>
        </div>
      </div>
    </AuthLayout>
  );
};

export default ForgotPasswordPage;