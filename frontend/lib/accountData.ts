// frontend/lib/accountData.ts
// The data part of closing an account (2026-12-05), moved out of SessionContext.deleteAccount unchanged so that the
// Firebase Emulator test (test/emulator/account_deletion.emulator.mjs) runs this exact code against real Auth,
// Firestore and Storage emulators. Order: the user's planning sessions, the public profile, then the profile photo.
// The caller re-authenticates first and deletes the auth user afterwards.
import { Firestore, collection, deleteDoc, doc, getDocs, query } from 'firebase/firestore';
import { FirebaseStorage, deleteObject, ref } from 'firebase/storage';

export type PhotoDeletion = 'deleted' | 'absent' | 'refused';

export async function deleteAccountData(
    db: Firestore,
    storage: FirebaseStorage | null,
    appId: string,
    uid: string,
    warn: (message: string, code: string) => void = (message, code) => console.warn(message, code),
): Promise<{ sessionsDeleted: number; photo: PhotoDeletion | 'no_storage' }> {
    const sessionsCollectionRef = collection(db, `artifacts/${appId}/users/${uid}/sessions`);
    const querySnapshot = await getDocs(query(sessionsCollectionRef));
    await Promise.all(querySnapshot.docs.map(d => deleteDoc(doc(sessionsCollectionRef, d.id))));
    await deleteDoc(doc(db, 'artifacts', appId, 'users', uid, 'profile', 'public'));

    // The uploaded profile photo (privacy, 2026-12-05) is removed with the account. Best effort: a photo that
    // was never uploaded is not an error, and a refused delete (Storage rules are managed outside this
    // repository) must not leave the account half-deleted, so it is logged and the deletion continues.
    let photo: PhotoDeletion | 'no_storage' = 'no_storage';
    if (storage) {
        try {
            await deleteObject(ref(storage, `profile_photos/${uid}`));
            photo = 'deleted';
        } catch (photoError: any) {
            if (photoError?.code === 'storage/object-not-found') {
                photo = 'absent';
            } else {
                photo = 'refused';
                warn("Profile photo could not be deleted:", photoError?.code || 'unknown');
            }
        }
    }
    return { sessionsDeleted: querySnapshot.docs.length, photo };
}
