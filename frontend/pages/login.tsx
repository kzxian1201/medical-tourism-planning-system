// frontend/pages/login.tsx
import React, { useState, useContext, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { SessionContext } from '../contexts/SessionContext';
import AuthLayout from '../components/layouts/AuthLayout';
import InputField from '../components/ui/InputField';
import Button from '../components/ui/Button';
import LoadingSpinner from '../components/ui/LoadingSpinner';
import { Notice } from '../components/ui/Notice';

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
            newErrors.email = 'Enter your email address.';
            hasError = true;
        }
        if (!formData.password) {
            newErrors.password = 'Enter your password.';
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
                setFormErrors({ general: result.error || "That email and password don't match. Check them and try again." });
            }
        } catch (err: any) {
            console.error('Login error:', err);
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
            <h1 className="text-h1 font-semibold text-gw-ink">Welcome back</h1>
            <p className="mt-2 text-body text-gw-ink-soft">Log in to pick up where you left off.</p>

            {formErrors.general && (
                <Notice tone="block" role="alert" className="mt-6">{formErrors.general}</Notice>
            )}

            <form onSubmit={handleLogin} noValidate className="mt-8">
                <InputField
                    label="Email address"
                    type="email"
                    name="email"
                    value={formData.email}
                    onChange={handleChange}
                    placeholder="name@example.com"
                    autoComplete="email"
                    spellCheck={false}
                    error={formErrors.email}
                />
                <InputField
                    label="Password"
                    type="password"
                    name="password"
                    value={formData.password}
                    onChange={handleChange}
                    autoComplete="current-password"
                    error={formErrors.password}
                />
                <div className="-mt-2 mb-6 text-right">
                    <Link href="/forgot-password" className="text-body-s text-gw-rain underline-offset-4 hover:underline">
                        Forgot password?
                    </Link>
                </div>
                <Button type="submit" fullWidth loading={loading}>
                    Log in
                </Button>
            </form>

            <p className="mt-8 border-t border-gw-stone pt-5 text-center text-body-s text-gw-ink-soft">
                Don&apos;t have an account?{' '}
                <Link href="/register" className="font-semibold text-gw-rain underline-offset-4 hover:underline">
                    Create an account
                </Link>
            </p>
        </AuthLayout>
    );
};

export default LoginPage;
