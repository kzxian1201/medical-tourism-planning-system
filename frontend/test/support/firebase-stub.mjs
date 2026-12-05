// frontend/test/support/firebase-stub.mjs
// In-memory stand-in for the firebase/* modules SessionContext imports (test only).
// Firestore documents live in `store` keyed by path; setDoc with { merge: true }
// replaces top-level fields and honours deleteField(), like Firestore.
// Nothing here talks to a network or a real Firebase project.

export const store = new Map();
export const writes = [];
export const control = {
  failNextSetDoc: false, holdNextSetDoc: null, failNextDeleteDoc: false, holdNextDeleteDoc: null,
};

// --- app / storage ---------------------------------------------------------
export const getApps = () => [];
export const getApp = () => ({ name: 'stub' });
export const initializeApp = () => ({ name: 'stub' });
export const getStorage = () => ({});
export const ref = () => ({});
export const uploadBytes = async () => ({ ref: {} });
export const getDownloadURL = async () => '';
export const deleteObject = async () => {};

// --- auth --------------------------------------------------------------------
let authCallback = null;
export const getAuth = () => ({ currentUser: null });
export function onAuthStateChanged(_auth, callback) {
  authCallback = callback;
  return () => { authCallback = null; };
}
// Synthetic tokens: `token-<uid>-<n>`, where n counts forced refreshes of that user.
export const tokenRequests = [];
const withToken = (user) => {
  if (!user || user.getIdToken) return user;
  let refreshes = 0;
  return {
    ...user,
    getIdToken: async (force = false) => {
      if (force) refreshes += 1;
      tokenRequests.push({ uid: user.uid, force });
      return `token-${user.uid}-${refreshes}`;
    },
  };
};
export const emitAuth = (user) => authCallback?.(withToken(user));
export const signOut = async () => {};
export const signInWithEmailAndPassword = async () => ({});
export const createUserWithEmailAndPassword = async () => ({});
export const sendPasswordResetEmail = async () => {};
export const reauthenticateWithCredential = async () => {};
export const EmailAuthProvider = { credential: () => ({}) };

// --- firestore ---------------------------------------------------------------
export class FieldValue {
  constructor(kind) { this.kind = kind; }
  isEqual(other) { return other instanceof FieldValue && other.kind === this.kind; }
}
export const deleteField = () => new FieldValue('delete');

let tick = 0;
export const Timestamp = {
  now() {
    tick += 1;
    return { seconds: 1_800_000_000 + tick, nanoseconds: 0, toMillis: () => (1_800_000_000 + tick) * 1000 };
  },
};

export const getFirestore = () => ({});
export const doc = (_db, ...segments) => ({ path: segments.join('/') });
export const collection = (_db, ...segments) => ({ path: segments.join('/') });
export const query = (c) => c;
export const orderBy = () => ({});
export const getDocs = async () => ({ docs: [] });
export const onSnapshot = () => () => {};
export const runTransaction = async () => {};

// Copies plain data; keeps other objects (e.g. Timestamp) as they are.
const copy = (v) => (Array.isArray(v) ? v.map(copy)
  : v && Object.getPrototypeOf(v) === Object.prototype
    ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, copy(x)])) : v);

const snapshot = (path) => ({
  exists: () => store.has(path),
  data: () => copy(store.get(path)),
});
export const reads = [];
export const getDoc = async ({ path }) => { reads.push(path); return snapshot(path); };
export const deletes = [];
export async function deleteDoc({ path }) {
  if (control.holdNextDeleteDoc) {
    const gate = control.holdNextDeleteDoc;
    control.holdNextDeleteDoc = null;
    await gate;
  }
  if (control.failNextDeleteDoc) {
    control.failNextDeleteDoc = false;
    throw new Error('stub: delete rejected');
  }
  store.delete(path);
  deletes.push(path);
}

export async function setDoc({ path }, data, options) {
  if (control.holdNextSetDoc) {
    const gate = control.holdNextSetDoc;
    control.holdNextSetDoc = null;
    await gate;
  }
  if (control.failNextSetDoc) {
    control.failNextSetDoc = false;
    throw new Error('stub: write rejected');
  }
  const next = options?.merge ? { ...(store.get(path) || {}) } : {};
  for (const [key, value] of Object.entries(data)) {
    if (value instanceof FieldValue) delete next[key];
    else next[key] = copy(value);
  }
  store.set(path, next);
  writes.push({ path, data });
}
