// frontend/contexts/SessionContext.tsx
import React, { createContext, useState, useEffect, useCallback, useMemo, ReactNode } from 'react';
import { initializeApp, getApps, getApp, FirebaseApp } from 'firebase/app';
import { getAuth, onAuthStateChanged, signOut as firebaseSignOut, signInWithEmailAndPassword, createUserWithEmailAndPassword, sendPasswordResetEmail as firebaseSendPasswordResetEmail, EmailAuthProvider, reauthenticateWithCredential, Auth, User } from 'firebase/auth';
import { getFirestore, doc, setDoc, getDoc, collection, query, orderBy, getDocs, Timestamp, deleteDoc, onSnapshot,Firestore, deleteField, FieldValue} from 'firebase/firestore';
import { getStorage, ref, uploadBytes, getDownloadURL, FirebaseStorage } from 'firebase/storage';
import { createBackendSession, messageForError, TokenSource } from '../lib/backendClient';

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

/**
 * The profile as stored after `setDoc(ref, saved, { merge: true })` succeeded on `prev`.
 * Top-level fields are replaced and deleteField() removes a field, as Firestore does.
 * Returns `prev` unchanged when it is not loaded (the next fetch provides it) or when
 * `saved` holds another sentinel whose stored value is not known here.
 */
export function mergeSavedProfile(prev: any, saved: any): any {
    if (prev == null) return prev;
    const next = { ...prev };
    for (const [key, value] of Object.entries(saved || {})) {
        if (value instanceof FieldValue) {
            if (!value.isEqual(deleteField())) return prev;
            delete next[key];
        } else {
            next[key] = value;
        }
    }
    return next;
}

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
    // Who is signed in now, for writes that finish after a sign-out or account switch.
    // Set only by the auth listener, synchronously, so it never lags behind an auth
    // change the way state read in an effect would (S6-B0 R1).
    const currentUserIdRef = React.useRef<string | null>(null);
    // Same rules; only used to ask the Firebase SDK for the user's ID token.
    const currentUserRef = React.useRef<User | null>(null);
    const [planError, setPlanError] = useState<string | null>(null);

    // Tokens for requests made on behalf of `uid` only: after a sign-out or account
    // switch, including one that happens while waiting, there is no token.
    const getIdTokenFor = useCallback((uid: string | null): TokenSource => async (forceRefresh) => {
        const user = currentUserRef.current;
        if (!user || !uid || user.uid !== uid) return null;
        const token = await user.getIdToken(forceRefresh);
        return currentUserRef.current?.uid === uid ? token : null;
    }, []);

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
                return "That email and password don't match. Check them and try again.";
            case 'auth/user-not-found':
                return "We couldn't find an account with that email address.";
            case 'auth/email-already-in-use':
                return 'An account with this email address already exists. Log in instead, or use a different email.';
            case 'auth/invalid-email':
                return "That email address doesn't look right. Check it and try again.";
            case 'auth/weak-password':
                return 'Choose a stronger password.';
            case 'auth/too-many-requests':
                return 'Too many attempts. Wait a few minutes, then try again.';
            case 'auth/requires-recent-login':
                return 'For your security, please log in again before doing this.';
            default:
                console.error("Unhandled Firebase Auth error:", error);
                return 'Something went wrong. Please try again in a moment.';
        }
    }, []);

    const register = useCallback(async (email: string, password: string) => {
        if (!authInstance) return { success: false, error: "Sign-in isn't available right now. Please try again later." };
        try {
            const userCredential = await createUserWithEmailAndPassword(authInstance, email, password);
            setFirebaseUserId(userCredential.user.uid);
            return { success: true };
        } catch (error: any) {
            console.error("Error registering:", error.message);
            return { success: false, error: handleAuthError(error) };
        }
    }, [handleAuthError]);

    const signIn = useCallback(async (email: string, password: string) => {
        if (!authInstance) return { success: false, error: "Sign-in isn't available right now. Please try again later." };
        try {
            const userCredential = await signInWithEmailAndPassword(authInstance, email, password);
            setFirebaseUserId(userCredential.user.uid);
            return { success: true };
        } catch (authError: any) {
            return { success: false, error: handleAuthError(authError) };
        }
    }, [handleAuthError]);

    const sendPasswordResetEmail = useCallback(async (email: string) => {
        if (!authInstance) return { success: false, error: "Sign-in isn't available right now. Please try again later." };
        try {
            await firebaseSendPasswordResetEmail(authInstance, email);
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

    // Finished plans (WS-04 RM-P7-WS04-08): the plan from the SSE `result` event is kept
    // only in this React state (`sessionState.final_report`, set by useMedicalAgent through
    // updateSessionState). It lives in memory in the current browser tab and is lost on
    // reload, sign-out or a new plan. It is NOT written to Firestore and NOT saved to the
    // account. Durable finished-plan persistence is an open Owner decision (D-A0 /
    // P7-OD-04, options FP-* in WS04_SESSION_FINISHED_PLAN_ARCHITECTURE.md); do not add a
    // Firestore write here without that decision. The former handleAgentResponse
    // transaction write path had no caller and expected a legacy response shape, so it
    // was removed rather than wired.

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
        setPlanError(null);
        try {
            // The server makes the session id and records who owns it.
            const newSessionId = await createBackendSession(backendUrl, getIdTokenFor(firebaseUserId));
            // Signed out or switched account meanwhile: this plan is nobody's here.
            if (currentUserIdRef.current !== firebaseUserId) return;

            const newSession = {
                ...getInitialSessionState(firebaseUserId, profileDataFromContext),
                sessionId: newSessionId
            };
            const newTimestamp = Timestamp.now();
            
            const greetingMessage = {
                id: newTimestamp.toMillis().toString() + "-agent",
                sender: "agent",
                type: "text",
                content: { prompt: "Hello! I am the GoWell MY planning assistant. How can I help you plan your medical trip today?" },
                timestamp: newTimestamp,
            };

            const sessionDocRef = doc(dbInstance, `artifacts/${appId}/users/${firebaseUserId}/sessions`, newSessionId);
            
            const initialState = {
                ...newSession,
                chat_history: [greetingMessage],
                timestamp: newTimestamp
            };

            await setDoc(sessionDocRef, initialState);
            if (currentUserIdRef.current !== firebaseUserId) return;

            setSessionState(initialState);
            safeLocalStorage.set(`lastActiveSessionId_${firebaseUserId}`, newSessionId);
            
            return initialState;
        } catch (error) {
            console.error("Error starting new plan:", (error as Error)?.name);
            if (currentUserIdRef.current === firebaseUserId) setPlanError(messageForError(error));
            throw error;
        } finally {
            setIsLoading(false);
        }
    }, [authReady, firebaseUserId, profileData, getIdTokenFor]);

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
            // startNewPlan() reads profileData, so mirror the stored profile now,
            // without another read. Only after a successful write; sessions
            // already started keep their own copy.
            if (uid === currentUserIdRef.current) {
                setProfileData((prev: any) => mergeSavedProfile(prev, profileDataToSave));
            }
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
            // No profile document now: the same {} fetchUserProfile() gives, so a
            // new plan no longer gets the wiped data. Sessions already started
            // keep their own copy.
            if (uid === currentUserIdRef.current) {
                setProfileData({});
            }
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
            return { success: false, error: "Please log in again, then try once more." };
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
            // Before any await: a pending save or wipe must see the new user at once.
            currentUserIdRef.current = user ? user.uid : null;
            currentUserRef.current = user;
            setPlanError(null);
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
        if (authReady && initialSessionLoaded && firebaseUserId && !isProfileLoading && !sessionState?.sessionId && !hasStartedPlanRef.current
            && currentUserIdRef.current === firebaseUserId) {
            hasStartedPlanRef.current = true;
            // The failure is shown through planError; the plan page offers another try.
            startNewPlan(profileData).catch(() => undefined);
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
                            // The session document never holds the finished plan (it is kept
                            // only in this tab's memory, see above), so a remote update must
                            // not replace the plan on screen with the document's null.
                            return { ...prev, ...remoteData, final_report: prev.final_report ?? remoteData.final_report ?? null };
                        }
                        return prev;
                    });
                }
            });

            return () => unsubscribe();
        }
    }, [authReady, firebaseUserId, sessionState.sessionId, isSaving]);

    const contextValue = useMemo(() => ({
        sessionState, updateSessionState, deleteSession, userId: firebaseUserId, userEmail, authReady, startNewPlan,
        fetchUserPlans, loadPlan, signIn, register, signOut, sendPasswordResetEmail, authInstance,
        fetchUserProfile, saveUserProfile, deleteUserProfile, uploadProfilePhoto, deleteAccount,
        isLoading, isSaving, profileData, isProfileLoading, getIdTokenFor, planError
    }), [
        sessionState, updateSessionState, deleteSession, firebaseUserId, userEmail, authReady, startNewPlan,
        fetchUserPlans, loadPlan, signIn, register, signOut, sendPasswordResetEmail, fetchUserProfile, saveUserProfile, deleteUserProfile, uploadProfilePhoto, deleteAccount,
        isLoading, isSaving, profileData, isProfileLoading, getIdTokenFor, planError
    ]);

    return (
        <SessionContext.Provider value={contextValue}>
            {children}
        </SessionContext.Provider>
    );
};