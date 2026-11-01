// frontend/contexts/SessionContext.tsx
import React, { createContext, useState, useEffect, useCallback, useMemo, ReactNode } from 'react';
import { initializeApp, getApps, getApp, FirebaseApp } from 'firebase/app';
import { getAuth, onAuthStateChanged, signOut as firebaseSignOut, signInWithEmailAndPassword, createUserWithEmailAndPassword, sendPasswordResetEmail as firebaseSendPasswordResetEmail, EmailAuthProvider, reauthenticateWithCredential, Auth, User } from 'firebase/auth';
import { getFirestore, doc, setDoc, getDoc, collection, query, orderBy, getDocs, Timestamp, deleteDoc, runTransaction,onSnapshot,Firestore} from 'firebase/firestore';
import { getStorage, ref, uploadBytes, getDownloadURL, FirebaseStorage } from 'firebase/storage';

const firebaseConfig = {
    apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY,
    authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN,
    projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID,
    storageBucket: process.env.NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET,
    messagingSenderId: process.env.NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID,
    appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID,
    measurementId: process.env.NEXT_PUBLIC_FIREBASE_MEASUREMENT_ID,
};

const appId = process.env.NEXT_PUBLIC_FIREBASE_APP_ID || 'default-app-id-from-env';
const backendUrl = process.env.NEXT_PUBLIC_BACKEND_BASE_URL || 'http://127.0.0.1:8000';

let firebaseAppInstance: FirebaseApp | null = null;
let dbInstance: Firestore | null = null;
let authInstance: Auth | null = null;
let storageInstance: FirebaseStorage | null = null;

try {
    if (getApps().length === 0) {
        if (firebaseConfig.apiKey && firebaseConfig.projectId && firebaseConfig.appId) {
            firebaseAppInstance = initializeApp(firebaseConfig);
            console.log("Firebase initialized successfully from environment variables.");
        } else {
            console.warn("Firebase config is incomplete. Firestore features will be disabled.");
        }
    } else {
        firebaseAppInstance = getApp();
        console.log("Firebase app already initialized.");
    }

    if (firebaseAppInstance) {
        dbInstance = getFirestore(firebaseAppInstance);
        authInstance = getAuth(firebaseAppInstance);
        storageInstance = getStorage(firebaseAppInstance);
    } else {
        dbInstance = null;
        authInstance = null;
        storageInstance = null;
    }
} catch (error) {
    console.error("Failed to initialize Firebase:", error);
    dbInstance = null;
    authInstance = null;
    storageInstance = null;
}

const safeLocalStorage = {
    get: (key: string) => {
        if (globalThis.window === undefined) return null;
        return localStorage.getItem(key);
    },
    set: (key: string, value: string) => {
        if (globalThis.window === undefined) return;
        localStorage.setItem(key, value);
    },
    remove: (key: string) => {
        if (globalThis.window === undefined) return;
        localStorage.removeItem(key);
    },
};

const clearSessionLocalStorage = () => {
    if (globalThis.window === undefined) return;
    Object.keys(localStorage).forEach((key) => {
        if (key.startsWith("lastActiveSessionId_")) {
            localStorage.removeItem(key);
        }
    });
};

export interface SessionState {
    sessionId: string | null;
    userId: string | null;
    current_stage: string;
    chat_history: any[];
    profileData: Record<string, any>;
    medicalDetails: Record<string, any>;
    travelArrangements: Record<string, any>;
    localLogistics: Record<string, any>;
    currentMedicalOptions: any[];
    currentFlightOptions: any[];
    currentAccommodationOptions: any[];
    final_report: any;
    timestamp: any;
}

export const SessionContext = createContext<any>(null);

const getInitialSessionState = (userId: string | null, profileData: any = {}): SessionState => ({
    sessionId: null,
    userId,
    current_stage: "initial_query",
    chat_history: [],
    profileData: {...profileData},
    medicalDetails: {
        purpose: '',
        destinationCountry: [],
        budgetRange: [0, 1000000],
        departureDate: '',
        travelFlexibility: '',
        urgencyLevel: '',
        accompanyingGuestsPresence: '',
        accompanyingGuestsCount: 0,
        preferredLanguageOfCare: [],
        hospital: null,
    },
    travelArrangements: {
        departureCity: '',
        returnDate: '',
        flightPreferences: [],
        accommodationRequirements: [],
        preferredAccommodationStarRating: [],
        visaAssistanceNeeded: '',
        flight: null,
        accommodation: null,
    },
    localLogistics: {
        airportPickupService: '',
        localTransportationNeeds: [],
        additionalLocalServices: [],
        hasSpecificDietaryNeeds: '',
        specificDietaryPreferences: [],
        localSimCardAssistance: '',
        leisureActivityInterest: [],
    },
    currentMedicalOptions: [],
    currentFlightOptions: [],
    currentAccommodationOptions: [],
    final_report: null,
    timestamp: null,
});

export const SessionProvider: React.FC<{children: ReactNode}> = ({ children }) => {
    const [sessionState, setSessionState] = useState<SessionState>(() => getInitialSessionState(null));
    const [authReady, setAuthReady] = useState<boolean>(false);
    const [firebaseUserId, setFirebaseUserId] = useState<string | null>(null);
    const [userEmail, setUserEmail] = useState<string | null>(null);
    const [initialSessionLoaded, setInitialSessionLoaded] = useState<boolean>(false);

    const [isLoading, setIsLoading] = useState<boolean>(false);
    const [isSaving, setIsSaving] = useState<boolean>(false);
    const [profileData, setProfileData] = useState<any>(null);
    const [isProfileLoading, setIsProfileLoading] = useState<boolean>(true);

    const hasStartedPlanRef = React.useRef<boolean>(false);

    const updateSessionState = useCallback((newState: Partial<SessionState>) => {
        setSessionState(prev => {
            return { ...prev, ...newState, timestamp: Timestamp.now() };
        });
    }, []);
        
    const deleteSession = useCallback(async (planId: string) => {
        if (!firebaseUserId || !planId || !dbInstance) return false;
        try {
            const docRef = doc(dbInstance, `artifacts/${appId}/users/${firebaseUserId}/sessions`, planId);
            const docSnap = await getDoc(docRef);
            
            if (!docSnap.exists()) {
                console.warn("Plan not found, cannot delete:", planId);
                return false;
            }
            
            await deleteDoc(docRef);
            return true;
        } catch (error) {
            console.error("Error deleting session:", error);
            return false;
        }
    }, [firebaseUserId]);

    const handleAuthError = useCallback((error: any) => {
        switch (error.code) {
            case 'auth/wrong-password':
            case 'auth/invalid-credential':
                return 'Wrong email or password. Please try again!';
            case 'auth/user-not-found':
                return 'There is no account registered with this email address!';
            case 'auth/email-already-in-use':
                return 'This email address has already been registered. Please try logging in or using a different email address!';
            case 'auth/invalid-email':
                return 'The email address format is invalid. Please check and try again!';
            case 'auth/weak-password':
                return 'The password is too weak. Please use a password of at least 6 characters!';
            case 'auth/too-many-requests':
                return 'Too many failed login attempts. Please try again later!';
            case 'auth/requires-recent-login':
                return 'This operation requires a recent login. Please log in again and try again!';
            default:
                console.error("Unhandled Firebase Auth error:", error);
                return 'An unexpected error occurred. Please try again later!';
        }
    }, []);

    const register = useCallback(async (email: string, password: string) => {
        if (!authInstance) return { success: false, error: "Firebase Auth not available." };
        try {
            const userCredential = await createUserWithEmailAndPassword(authInstance, email, password);
            console.log("User registered with email:", userCredential.user.email);
            setFirebaseUserId(userCredential.user.uid);
            return { success: true };
        } catch (error: any) {
            console.error("Error registering:", error.message);
            return { success: false, error: handleAuthError(error) };
        }
    }, [handleAuthError]);

    const signIn = useCallback(async (email: string, password: string) => {
        if (!authInstance) return { success: false, error: "Firebase Auth not available." };
        try {
            const userCredential = await signInWithEmailAndPassword(authInstance, email, password);
            setFirebaseUserId(userCredential.user.uid);
            return { success: true };
        } catch (authError: any) {
            return { success: false, error: handleAuthError(authError) };
        }
    }, [handleAuthError]);

    const sendPasswordResetEmail = useCallback(async (email: string) => {
        if (!authInstance) return { success: false, error: "Firebase Auth not available." };
        try {
            await firebaseSendPasswordResetEmail(authInstance, email);
            console.log("Password reset email sent to:", email);
            return { success: true, message: 'A password reset link has been sent to your email!' };
        } catch (error: any) {
            console.error("Error sending password reset email:", error.message);
            return { success: false, error: handleAuthError(error)  };
        }
    }, [handleAuthError]);

    const signOut = useCallback(async () => {
        if (!authInstance) {
            console.warn("Auth instance not available. Cannot sign out.");
            return;
        }
        try {
            await firebaseSignOut(authInstance);
            console.log("User signed out. onAuthStateChanged will handle state change.");
            clearSessionLocalStorage();
        } catch (error) {
            console.error("Error signing out:", error);
        }
    }, []);

    const handleAgentResponse = useCallback(async (backendResponse: any, planSessionId = sessionState.sessionId) => {
        console.log("CRITICAL DEBUG: The raw backendResponse is:", backendResponse);

        const rawResponseText = typeof backendResponse === 'string' ? backendResponse : JSON.stringify(backendResponse);
        
        if (rawResponseText.trim().toLowerCase() === 'hi' || rawResponseText.trim().toLowerCase() === 'hello') {
            const errorMessage = "Invalid backend response received.";
            setSessionState(prev => ({
            ...prev,
            chat_history: [...(prev.chat_history || []), {
                id: Timestamp.now().toMillis().toString() + "-error",
                sender: "agent",
                type: "text",
                content: { prompt: "Sorry, there was a problem with our service." },
                timestamp: Timestamp.now(),
            }]
            }));
            setIsLoading(false);
            setIsSaving(false);
            return { success: false, error: errorMessage };
        }
        
        if (!backendResponse || typeof backendResponse !== 'object') {
            setSessionState(prev => ({
                ...prev,
                chat_history: [...(prev.chat_history || []), {
                    id: Timestamp.now().toMillis().toString() + "-error",
                    sender: "agent",
                    type: "text",
                    content: { prompt: "Sorry, there was a problem receiving a valid response." },
                    timestamp: Timestamp.now(),
                }]
            }));
            setIsLoading(false);
            setIsSaving(false);
            return { success: false, error: "Invalid backend response." };
        }

        if (!dbInstance || !firebaseUserId || !planSessionId) {
            return { success: false, error: "Service unavailable." };
        }

        setIsSaving(true);
        try {
            let { agent_response, updated_session_state } = backendResponse;

            if (!agent_response && backendResponse?.message_type) {
                agent_response = {
                    message_type: backendResponse.message_type,
                    content: backendResponse.content
                };
                updated_session_state = backendResponse.updated_session_state || {};
            }

            if (typeof agent_response?.content !== "object") {
                console.warn("Backend response invalid, applying fallback.");
                agent_response = {
                    message_type: "text",
                    content: { prompt: typeof backendResponse === "string" ? backendResponse : "Sorry, the agent response was invalid." }
                };
                updated_session_state = updated_session_state || {};
            }

            const newTimestamp = Timestamp.now();
            const newAgentMessage = {
                id: newTimestamp.toMillis().toString() + "-agent",
                sender: "agent",
                type: agent_response.message_type,
                content: agent_response.content,
                timestamp: newTimestamp,
            };

            const sessionDocRef = doc(dbInstance, `artifacts/${appId}/users/${firebaseUserId}/sessions`, planSessionId);

            await runTransaction(dbInstance, async (transaction) => {
                const sessionDoc = await transaction.get(sessionDocRef);

                let currentData: any;
                if (sessionDoc.exists()) {
                    currentData = sessionDoc.data();
                } else {
                    console.warn("Session document does not exist, creating new one.");
                    currentData = {
                        chat_history: [],
                        session_state: {},
                        timestamp: newTimestamp,
                    };
                }

                const newChatHistory = [...(currentData.chat_history || []), newAgentMessage];

                const updatedState = {
                    ...currentData,
                    ...updated_session_state,
                    chat_history: newChatHistory,
                    timestamp: newTimestamp,
                };

                transaction.set(sessionDocRef, updatedState, { merge: true });
            });

            return { success: true };
        } catch (error: any) {
            console.error("Error handling agent response:", error.message);
            setSessionState(prev => {
                const newChatHistory = [...(prev.chat_history || []), {
                    id: Timestamp.now().toMillis().toString() + "-error",
                    sender: "agent",
                    type: "text",
                    content: { prompt: "Sorry, there was a problem processing your request." },
                    timestamp: Timestamp.now(),
                }];
                return { ...prev, chat_history: newChatHistory };
            });
            return { success: false, error: error.message };
        } finally {
            setIsSaving(false);
        }
    }, [firebaseUserId, sessionState.sessionId]);
    
    const loadPlan = useCallback(async (planSessionId: string, currentUserId: string) => {
        if (!dbInstance || !currentUserId || !planSessionId) {
            return false;
        }
        try {
            const planDocRef = doc(dbInstance, `artifacts/${appId}/users/${currentUserId}/sessions`, planSessionId);
            const docSnap = await getDoc(planDocRef);
            
            if (docSnap.exists()) {
                const loadedData = docSnap.data();
                setSessionState(loadedData && typeof loadedData === 'object' ? (loadedData as SessionState) : getInitialSessionState(firebaseUserId));
                safeLocalStorage.set(`lastActiveSessionId_${currentUserId}`, planSessionId);
                return true;
            } else {
                safeLocalStorage.remove(`lastActiveSessionId_${currentUserId}`);
                return false;
            }
        } catch (error) {
            console.error("Error loading historical plan:", error);
            return false;
        }
    }, [firebaseUserId]);

    const startNewPlan = useCallback(async (profileDataFromContext = profileData) => {
        if (!authReady || !firebaseUserId || !dbInstance) {
            console.warn("Cannot start plan: Auth not ready or DB missing.");
            return;
        }
        setIsLoading(true);
        const newSessionId = typeof crypto?.randomUUID === 'function'
            ? crypto.randomUUID()
            : `${Date.now()}-${Math.random().toString(36).substring(2, 11)}`;
            
        const newSession = {
            ...getInitialSessionState(firebaseUserId, profileDataFromContext),
            sessionId: newSessionId
        };
        try {
            const newTimestamp = Timestamp.now();
            
            const greetingMessage = {
                id: newTimestamp.toMillis().toString() + "-agent",
                sender: "agent",
                type: "text",
                content: { prompt: "Hello! I am your GoCare AI Agent. How can I help you plan your medical trip today?" },
                timestamp: newTimestamp,
            };

            const sessionDocRef = doc(dbInstance, `artifacts/${appId}/users/${firebaseUserId}/sessions`, newSessionId);
            
            const initialState = {
                ...newSession,
                chat_history: [greetingMessage],
                timestamp: newTimestamp
            };

            await setDoc(sessionDocRef, initialState);
            
            setSessionState(initialState);
            safeLocalStorage.set(`lastActiveSessionId_${firebaseUserId}`, newSessionId);
            console.log("Started a new plan successfully:", newSessionId);
            
            return initialState;
        } catch (error) {
            console.error("Error starting new plan:", error);
            throw error;
        } finally {
            setIsLoading(false);
        }
    }, [authReady, firebaseUserId, profileData]);

    const fetchUserPlans = useCallback(async () => {
        if (!dbInstance || !firebaseUserId) return [];
        try {
            const plansCollectionRef = collection(dbInstance, `artifacts/${appId}/users/${firebaseUserId}/sessions`);
            const q = query(plansCollectionRef, orderBy("timestamp", "desc"));
            const querySnapshot = await getDocs(q);
            const plansList = querySnapshot.docs.map(doc => ({
                id: doc.id,
                ...doc.data()
            }));
            return plansList;
        } catch (error) {
            console.error("Error fetching user plans:", error);
            return [];
        }
    }, [firebaseUserId]);

    const fetchUserProfile = useCallback(async (userId: string) => {
        setIsProfileLoading(true);
        if (!dbInstance || !userId) {
            setIsProfileLoading(false);
            return null;
        }
        try {
            const userProfileRef = doc(dbInstance, `artifacts/${appId}/users/${userId}/profile`, 'public');
            const docSnap = await getDoc(userProfileRef);
            if (docSnap.exists()) {
                setProfileData(docSnap.data());
                return docSnap.data();
            } else {
                setProfileData({});
                return {};
            }
        } catch (error) {
            console.error("Error fetching user profile:", error);
            setProfileData({});
            return {};
        } finally {
            setIsProfileLoading(false);
        }
    }, []);

    const saveUserProfile = useCallback(async (uid: string, profileDataToSave: any) => {
        if (!uid) throw new Error("User ID is required to save profile.");
        if (!dbInstance) return false;
        setIsSaving(true);
        try {
            const userDocRef = doc(dbInstance, 'artifacts', appId, 'users', uid, 'profile', 'public');
            await setDoc(userDocRef, profileDataToSave, { merge: true });
            return true;
        } catch (error) {
            console.error("Error saving profile:", error);
            return false;
        } finally {
            setIsSaving(false);
        }
    }, []);

    const deleteUserProfile = useCallback(async (uid: string) => {
        if (!uid) throw new Error("User ID is required to delete profile.");
        if (!dbInstance) return false;
        setIsSaving(true);
        try {
            const userProfileDocRef = doc(dbInstance, 'artifacts', appId, 'users', uid, 'profile', 'public');
            await deleteDoc(userProfileDocRef);
            return true;
        } catch (error) {
            console.error("Error deleting profile:", error);
            return false;
        } finally {
            setIsSaving(false);
        }
    }, []);
    
    const uploadProfilePhoto = useCallback(async (uid: string, file: File) => {
        if (!uid || !file || !storageInstance) return null;
        try {
            const storageRef = ref(storageInstance, `profile_photos/${uid}`);
            const uploadResult = await uploadBytes(storageRef, file);
            const photoURL = await getDownloadURL(uploadResult.ref);
            return photoURL;
        } catch (error) {
            console.error("Error uploading profile photo:", error);
            return null;
        }
    }, []);

    const reauthenticateUser = useCallback(async (email: string, password: string) => {
        try {
            if (!authInstance?.currentUser) throw new Error("No user");
            const credential = EmailAuthProvider.credential(email, password);
            await reauthenticateWithCredential(authInstance.currentUser, credential);
            return { success: true };
        } catch (error: any) {
            return { success: false, error: handleAuthError(error) };
        }
    }, [handleAuthError]);

    const deleteAccount = useCallback(async (email: string, password: string) => {
        if (!authInstance || !dbInstance || !firebaseUserId) {
            return { success: false, error: "Firebase services or user ID not available." };
        }

        try {
            const reauth = await reauthenticateUser(email, password);
            if (!reauth.success) return reauth;

            const sessionsCollectionRef = collection(dbInstance, `artifacts/${appId}/users/${firebaseUserId}/sessions`);
            const querySnapshot = await getDocs(query(sessionsCollectionRef));
            await Promise.all(querySnapshot.docs.map(d => deleteDoc(doc(sessionsCollectionRef, d.id))));
            await deleteDoc(doc(dbInstance, 'artifacts', appId, 'users', firebaseUserId, 'profile', 'public'));

            if (authInstance.currentUser) {
                await authInstance.currentUser.delete();
            }
            clearSessionLocalStorage();

            return { success: true };
        } catch (error: any) {
            console.error("Error deleting account:", error);
            return { success: false, error: handleAuthError(error) };
        }
    }, [firebaseUserId, handleAuthError, reauthenticateUser]);

    useEffect(() => {
        if (!authInstance) {
            setAuthReady(true);
            setInitialSessionLoaded(true);
            return;
        }

        const unsubscribe = onAuthStateChanged(authInstance, async (user: User | null) => {
            if (user) {
                const currentUserId = user.uid;
                setFirebaseUserId(currentUserId);
                setUserEmail(user.email);

                await fetchUserProfile(currentUserId);

                const lastActiveSessionId = safeLocalStorage.get(`lastActiveSessionId_${currentUserId}`);
                if (lastActiveSessionId) {
                    const loaded = await loadPlan(lastActiveSessionId, currentUserId);
                    if (loaded) {
                        safeLocalStorage.set(`lastActiveSessionId_${currentUserId}`, lastActiveSessionId);
                    } else {
                        console.warn("Could not load last active session. Clearing cache.");
                        safeLocalStorage.remove(`lastActiveSessionId_${currentUserId}`);
                    }
                } else {
                    setSessionState(getInitialSessionState(currentUserId));
                }
            } else {
                setFirebaseUserId(null);
                setUserEmail(null);
                setSessionState(getInitialSessionState(null));
                clearSessionLocalStorage();
                setProfileData(null);
            }
            
            setInitialSessionLoaded(true);
            setAuthReady(true);
        });

        return () => unsubscribe();
    }, [fetchUserProfile, loadPlan]);

    useEffect(() => {
        if (authReady && initialSessionLoaded && firebaseUserId && !isProfileLoading && !sessionState?.sessionId && !hasStartedPlanRef.current) {
            hasStartedPlanRef.current = true;
            startNewPlan(profileData);
        }
    }, [authReady, firebaseUserId, sessionState?.sessionId, isProfileLoading, profileData, startNewPlan, initialSessionLoaded]);

    useEffect(() => {
        if (authReady && dbInstance && firebaseUserId && sessionState.sessionId) {
            const sessionDocRef = doc(
                dbInstance,
                `artifacts/${appId}/users/${firebaseUserId}/sessions`,
                sessionState.sessionId
            );

            const unsubscribe = onSnapshot(sessionDocRef, (docSnap) => {
                if (docSnap.exists()) {
                    const remoteData = docSnap.data();

                    setSessionState((prev) => {
                        if (
                            !isSaving &&
                            (remoteData.timestamp?.seconds > prev.timestamp?.seconds ||
                            (
                                remoteData.timestamp?.seconds === prev.timestamp?.seconds &&
                                remoteData.timestamp?.nanoseconds > prev.timestamp?.nanoseconds
                            ))
                        ) {
                            return { ...prev, ...remoteData };
                        }
                        return prev;
                    });
                }
            });

            return () => unsubscribe();
        }
    }, [authReady, firebaseUserId, sessionState.sessionId, isSaving]);

    const contextValue = useMemo(() => ({
        sessionState, updateSessionState, deleteSession, handleAgentResponse, userId: firebaseUserId, userEmail, authReady, startNewPlan,
        fetchUserPlans, loadPlan, signIn, register, signOut, sendPasswordResetEmail, authInstance,
        fetchUserProfile, saveUserProfile, deleteUserProfile, uploadProfilePhoto, deleteAccount,
        isLoading, isSaving, profileData, isProfileLoading
    }), [
        sessionState, updateSessionState, deleteSession, handleAgentResponse, firebaseUserId, userEmail, authReady, startNewPlan,
        fetchUserPlans, loadPlan, signIn, register, signOut, sendPasswordResetEmail, fetchUserProfile, saveUserProfile, deleteUserProfile, uploadProfilePhoto, deleteAccount,
        isLoading, isSaving, profileData, isProfileLoading
    ]);

    return (
        <SessionContext.Provider value={contextValue}>
            {children}
        </SessionContext.Provider>
    );
};