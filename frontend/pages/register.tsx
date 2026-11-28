// frontend/pages/register.tsx
import React, { useState, useContext, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { SessionContext } from '../contexts/SessionContext';
import AuthLayout from '../components/layouts/AuthLayout';
import InputField from '../components/ui/InputField';
import Button from '../components/ui/Button';
import { Notice } from '../components/ui/Notice';
import LoadingSpinner from '../components/ui/LoadingSpinner';

const validatePassword = (password: string): string => {
    if (password.length < 8) return "Use at least 8 characters.";
    if (!/[A-Z]/.test(password)) return "Add at least one uppercase letter.";
    if (!/[a-z]/.test(password)) return "Add at least one lowercase letter.";
    if (!/\d/.test(password)) return "Add at least one number.";
    if (!/[!@#$%^&*(),.?":{}|<>]/.test(password)) return "Add at least one symbol, such as ! or #.";
    return '';
};

const validateEmail = (email: string): string => {
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return emailRegex.test(email) ? '' : "That email address doesn't look right. Check it and try again.";
}

const RegisterPage: React.FC = () => {
  const { register, authReady, userId } = useContext(SessionContext) as any;
  const router = useRouter();

  const [formData, setFormData] = useState({
    email: '',
    password: '',
    confirmPassword: '',
    agreedToTerms: false
  });
  
  const [formErrors, setFormErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState<boolean>(false);

  useEffect(() => {
    if (authReady && userId) {
      router.push('/');
    }
  }, [authReady, userId, router]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value, type, checked } = e.target;
    setFormData(prevData => ({
      ...prevData,
      [name]: type === 'checkbox' ? checked : value
    }));
    setFormErrors(prevErrors => ({ ...prevErrors, [name]: '' }));
  };

  const handleRegister = async (e: React.SyntheticEvent) => {
    e.preventDefault();
    setFormErrors({});
    setLoading(true);

    let hasError = false;
    const newErrors: Record<string, string> = {};

    const emailError = validateEmail(formData.email);
    if (emailError) {
        newErrors.email = emailError;
        hasError = true;
    }

    const passwordError = validatePassword(formData.password);
    if (passwordError) {
        newErrors.password = passwordError;
        hasError = true;
    }

    if (formData.password !== formData.confirmPassword) {
      newErrors.confirmPassword = "These passwords don't match.";
      hasError = true;
    }
    
    if (!formData.agreedToTerms) {
        newErrors.agreedToTerms = 'To create an account, please agree to the Privacy Policy and Terms of Service.';
        hasError = true;
    }

    if (hasError) {
      setFormErrors(newErrors);
      setLoading(false);
      return;
    }

    try {
      const result = await register(formData.email, formData.password);
      if (result.success) {
        router.push('/profile');
      } else {
        setFormErrors({ general: result.error || "We couldn't create your account. Please try again." });
      }
    } catch (err: any) {
      console.error('Registration error:', err);
      setFormErrors({ general: 'Something went wrong. Please try again in a moment.' });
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
      <h1 className="text-h1 font-semibold text-gw-ink">Create your account</h1>
      <p className="mt-2 text-body text-gw-ink-soft">Plan a medical trip at your own pace.</p>

      {formErrors.general && (
        <Notice tone="block" role="alert" className="mt-6">{formErrors.general}</Notice>
      )}

      <form onSubmit={handleRegister} noValidate className="mt-8">
        <InputField label="Email address" type="email" name="email" value={formData.email} onChange={handleChange}
                    placeholder="name@example.com" autoComplete="email" spellCheck={false} error={formErrors.email} />
        <InputField label="Password" type="password" name="password" value={formData.password} onChange={handleChange}
                    autoComplete="new-password" error={formErrors.password}
                    hint="At least 8 characters, with an uppercase letter, a lowercase letter, a number and a symbol." />
        <InputField label="Confirm password" type="password" name="confirmPassword" value={formData.confirmPassword}
                    onChange={handleChange} autoComplete="new-password" error={formErrors.confirmPassword} />

        <div className="mb-6">
          <label htmlFor="agreedToTerms"
                 className="flex min-h-[44px] cursor-pointer items-start gap-3 rounded-control border border-gw-control bg-gw-rice p-3 text-body-s text-gw-ink">
            <input type="checkbox" id="agreedToTerms" name="agreedToTerms" checked={formData.agreedToTerms} onChange={handleChange}
                   aria-invalid={formErrors.agreedToTerms ? true : undefined}
                   aria-describedby={formErrors.agreedToTerms ? 'agreedToTerms-error' : undefined}
                   className="mt-0.5 h-5 w-5 shrink-0 accent-gw-rain" />
            <span>
              I agree to the <Link href="/privacy-policy" className="font-semibold text-gw-rain underline underline-offset-2">Privacy Policy</Link> and{' '}
              <Link href="/terms-of-service" className="font-semibold text-gw-rain underline underline-offset-2">Terms of Service</Link>.
            </span>
          </label>
          {formErrors.agreedToTerms && (
            <p id="agreedToTerms-error" className="mt-1.5 text-body-s text-gw-block-fg">{formErrors.agreedToTerms}</p>
          )}
        </div>

        <Button type="submit" fullWidth loading={loading}>
          Create account
        </Button>
      </form>

      <p className="mt-8 border-t border-gw-stone pt-5 text-center text-body-s text-gw-ink-soft">
        Already have an account?{' '}
        <Link href="/login" className="font-semibold text-gw-rain underline-offset-4 hover:underline">Log in</Link>
      </p>
    </AuthLayout>
  );
};

export default RegisterPage;
