// frontend/pages/register.tsx
import React, { useState, useContext, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { SessionContext } from '../contexts/SessionContext';
import AuthLayout from '../components/layouts/AuthLayout';
import InputField from '../components/ui/InputField';
import LiquidGlassButton from '../components/ui/LiquidGlassButton';
import LoadingSpinner from '../components/ui/LoadingSpinner';

const validatePassword = (password: string): string => {
    if (password.length < 8) return "Password must be at least 8 characters long!";
    if (!/[A-Z]/.test(password)) return "Password must contain at least one uppercase letter!";
    if (!/[a-z]/.test(password)) return "Password must contain at least one lowercase letter!";
    if (!/\d/.test(password)) return "Password must contain at least one number!";
    if (!/[!@#$%^&*(),.?":{}|<>]/.test(password)) return "Password must contain at least one special character!";
    return '';
};

const validateEmail = (email: string): string => {
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return emailRegex.test(email) ? '' : 'Please enter a valid email address!';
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
      newErrors.confirmPassword = 'Passwords do not match!';
      hasError = true;
    }
    
    if (!formData.agreedToTerms) {
        newErrors.agreedToTerms = 'You must agree to the Terms of Service and Privacy Policy to register.';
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
        setFormErrors({ general: result.error || 'Failed to create account.' });
      }
    } catch (err: any) {
      console.error('Registration error:', err);
      setFormErrors({ general: 'An unexpected error occurred.' });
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
            <div className="text-center mb-8">
              <h2 className="text-3xl font-extrabold text-white">Create Account</h2>
              <p className="text-gray-400 mt-2">Start your personalized medical journey.</p>
            </div>

            {formErrors.general && (
              <div className="mb-6 p-4 bg-red-900/30 border border-red-500/50 rounded-xl text-red-400 text-sm text-center">
                  {formErrors.general}
              </div>
            )}

            {loading ? (
                <div className="py-8"><LoadingSpinner messageType="auth" /></div>
            ) : (
                <form onSubmit={handleRegister} className="space-y-4">
                  <InputField label="Email Address" type="email" name="email" value={formData.email} onChange={handleChange} placeholder="your-email@example.com" />
                  {formErrors.email && <p className="text-red-400 text-left text-sm mt-1">{formErrors.email}</p>}
                  
                  <InputField label="Password" type="password" name="password" value={formData.password} onChange={handleChange} placeholder="••••••••" />
                  {formErrors.password && <p className="text-red-400 text-left text-sm mt-1">{formErrors.password}</p>}
                  
                  <InputField label="Confirm Password" type="password" name="confirmPassword" value={formData.confirmPassword} onChange={handleChange} placeholder="••••••••" />
                  {formErrors.confirmPassword && <p className="text-red-400 text-left text-sm mt-1">{formErrors.confirmPassword}</p>}
                  
                  <div className="flex items-start mt-4 bg-black/20 p-3 rounded-xl border border-gray-700/50">
                    <input type="checkbox" id="agreedToTerms" name="agreedToTerms" checked={formData.agreedToTerms} onChange={handleChange} className="mt-1 mr-3 h-4 w-4 rounded border-gray-600 text-primary focus:ring-primary-dark bg-gray-700" />
                    <label htmlFor="agreedToTerms" className="text-sm text-gray-300 select-none">
                      I agree to the <Link href="/privacy-policy" passHref className="text-primary hover:underline transition-colors">Privacy Policy</Link> and <Link href="/terms-of-service" passHref className="text-primary hover:underline transition-colors">Terms of Service</Link>.
                    </label>
                  </div>
                  {formErrors.agreedToTerms && <p className="text-red-400 text-left text-sm mt-1">{formErrors.agreedToTerms}</p>}
                  
                  <LiquidGlassButton type="submit" className="w-full mt-4" disabled={loading}>
                    Register
                  </LiquidGlassButton>
                </form>
            )}

            <div className="border-t border-gray-600/40 mt-8 pt-4 text-center text-gray-300">
              Already have an account? <Link href="/login" className="text-primary hover:text-primary-light transition-colors">Log In</Link>
            </div>
          </div>
        </div>
      </div>
    </AuthLayout>
  );
};

export default RegisterPage;