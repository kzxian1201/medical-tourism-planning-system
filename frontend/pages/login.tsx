// frontend/pages/login.tsx
import React, { useState, useContext, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { SessionContext } from '../contexts/SessionContext';
import AuthLayout from '../components/layouts/AuthLayout';
import InputField from '../components/ui/InputField';
import LiquidGlassButton from '../components/ui/LiquidGlassButton';
import LoadingSpinner from '../components/ui/LoadingSpinner';

const LoginPage: React.FC = () => {
    const { signIn, authReady, userId } = useContext(SessionContext) as any;
    const router = useRouter();

    const [formData, setFormData] = useState({
        email: '',
        password: '',
    });
    const [formErrors, setFormErrors] = useState<Record<string, string>>({});
    const [loading, setLoading] = useState<boolean>(false);

    useEffect(() => {
        if (authReady && userId) {
        router.push('/');
        }
    }, [authReady, userId, router]);

    const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
        const { name, value } = e.target;
        setFormData(prevData => ({ ...prevData, [name]: value }));
        setFormErrors(prevErrors => ({ ...prevErrors, [name]: '' }));
    };

    const handleLogin = async (e?: React.SyntheticEvent) => {
        if (e) e.preventDefault();
        setFormErrors({});
        setLoading(true);
        
        let hasError = false;
        const newErrors: Record<string, string> = {};

        if (!formData.email) {
            newErrors.email = 'Email is required!';
            hasError = true;
        }
        if (!formData.password) {
            newErrors.password = 'Password is required!';
            hasError = true;
        }

        if (hasError) {
            setFormErrors(newErrors);
            setLoading(false);
            return;
        }

        try {
            const result = await signIn(formData.email, formData.password);
            if (result.success) {
                router.push('/');
            } else {
                setFormErrors({ general: result.error || 'Invalid email or password. Please try again.' });
            }
        } catch (err: any) {
            console.error('Login error:', err);
            setFormErrors({ general: 'An unexpected error occurred. Please try again.' });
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
                            <h2 className="text-3xl font-extrabold text-white">Welcome Back</h2>
                            <p className="text-gray-400 mt-2">Log in to continue your journey.</p>
                        </div>

                        {formErrors.general && (
                            <div className="mb-6 p-4 bg-red-900/30 border border-red-500/50 rounded-xl text-red-400 text-sm text-center">
                                {formErrors.general}
                            </div>
                        )}

                        {loading ? (
                            <div className="py-8"><LoadingSpinner messageType="auth" /></div>
                        ) : (
                            <form onSubmit={handleLogin} className="space-y-5">
                                <InputField
                                    label="Email Address"
                                    type="email"
                                    name="email"
                                    value={formData.email}
                                    onChange={handleChange}
                                    placeholder="your-email@example.com"
                                />
                                {formErrors.email && (
                                    <p className="text-red-400 text-left text-sm mt-1">{formErrors.email}</p>
                                )}

                                <InputField
                                    label="Password"
                                    type="password"
                                    name="password"
                                    value={formData.password}
                                    onChange={handleChange}
                                    placeholder="••••••••"
                                />
                                {formErrors.password && (
                                    <p className="text-red-400 text-left text-sm mt-1">{formErrors.password}</p>
                                )}
                                <div className="text-right pt-2">
                                    <Link href="/forgot-password" className="text-sm text-primary hover:text-primary-light transition-colors">
                                        Forgot Password?
                                    </Link>
                                </div>
                                <LiquidGlassButton type="submit" className="w-full mt-6" disabled={loading}>
                                    Log In
                                </LiquidGlassButton>
                            </form>
                        )}

                        <div className="border-t border-gray-600/40 mt-8 pt-4 text-center text-gray-300">
                            Don&apos;t have an account?{' '}
                            <Link href="/register" className="text-primary hover:text-primary-light transition-colors">
                                Sign Up
                            </Link>
                        </div>
                    </div>
                </div>
            </div>
        </AuthLayout>
    );
};

export default LoginPage;