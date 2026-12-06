// frontend/pages/profile/index.tsx
import React, { useState, useContext, useEffect, useRef } from 'react';
import { useRouter } from 'next/router';
import { SessionContext } from '../../contexts/SessionContext';
import LoadingSpinner from '../../components/ui/LoadingSpinner';
import InputField from '../../components/ui/InputField';
import Button from '../../components/ui/Button';
import { Notice } from '../../components/ui/Notice';
import SingleSelectPillBoxField from '../../components/ui/SingleSelectPillBoxField';
import MultiSelectPillBoxField from '../../components/ui/MultiSelectPillBoxField';
import Dialog from '../../components/ui/Dialog';
import { deleteField } from 'firebase/firestore';
import { AlertTriangle } from 'lucide-react';

// Pick-list vocabulary is project-authored (2026-12-04): the quarantined seed files are no longer imported.
import { MEDICAL_PURPOSE_OPTIONS, ACCESSIBILITY_OPTIONS } from '../../lib/profileVocabulary';

const DIETARY_OPTIONS = [
  { value: 'Halal', label: 'Halal' },
  { value: 'Vegetarian', label: 'Vegetarian' },
  { value: 'Vegan', label: 'Vegan' },
  { value: 'Gluten-Free', label: 'Gluten-Free' },
  { value: 'No Seafood', label: 'No Seafood' },
  { value: 'No Restrictions', label: 'No Restrictions' }
];

// One profile section: heading and a short purpose line beside the fields on wide screens,
// stacked above them on narrow ones. Both columns are min-w-0 so long content wraps instead of
// squeezing its neighbour.
const ProfileSection: React.FC<{ id: string; title: string; intro?: React.ReactNode; optional?: boolean; children: React.ReactNode }> = ({
  id, title, intro, optional = false, children,
}) => (
  <section aria-labelledby={id} className="grid grid-cols-1 gap-x-12 gap-y-5 px-5 py-7 sm:px-8 lg:grid-cols-[minmax(0,15rem)_minmax(0,1fr)] lg:py-9">
    <div className="min-w-0">
      <h2 id={id} className="font-display text-[28px] font-semibold leading-tight text-gw-ink text-balance">
        {title}
        {optional && <span className="ml-2 align-middle font-sans text-body-s font-normal text-gw-ink-soft">(Optional)</span>}
      </h2>
      {intro && <p className="mt-2 max-w-[48ch] text-body-s text-gw-ink-soft text-pretty">{intro}</p>}
    </div>
    <div className="min-w-0">{children}</div>
  </section>
);

const ProfilePage: React.FC = () => {
  const {
    userId,
    userEmail,
    authReady,
    fetchUserProfile,
    uploadProfilePhoto,
    saveUserProfile,
    deleteUserProfile,
    deleteAccount,
    isSaving
  } = useContext(SessionContext) as any;

  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [profileData, setProfileData] = useState<any>({
    profilePhotoUrl: '',
    isPersonalizationEnabled: true,
    nationality: '',
    originCity: '',
    departureDate: '',
    returnDate: '',
    treatmentDate: '',
    estimatedBudget: '',
    medicalPurpose: '',
    medicalHistory: '',
    dietaryNeeds: [],
    accessibilityNeeds: [],
    medicalAllergies: [],
  });
  
  const [originalProfileData, setOriginalProfileData] = useState<any>({});
  const [loading, setLoading] = useState<boolean>(true);
  const [modalOpen, setModalOpen] = useState<boolean>(false);
  const [modalAction, setModalAction] = useState<'updateProfile' | 'profile' | 'account' | null>(null);
  const [message, setMessage] = useState<string>('');
  // The tone is set with the message, never guessed from its wording.
  const [messageTone, setMessageTone] = useState<'pass' | 'info' | 'block'>('info');
  const [justSaved, setJustSaved] = useState<boolean>(false);
  const say = (text: string, tone: 'pass' | 'info' | 'block') => { setMessage(text); setMessageTone(tone); };
  const [initialLoad, setInitialLoad] = useState<boolean>(true);
  const [showRequired, setShowRequired] = useState<boolean>(false);

  const medicalPurposeOptions = MEDICAL_PURPOSE_OPTIONS;
  const dynamicAccessibilityOptions = ACCESSIBILITY_OPTIONS;

  useEffect(() => {
    if (authReady && !userId) router.push('/login');
  }, [authReady, userId, router]);

  useEffect(() => {
    const loadProfile = async () => {
      if (authReady && userId) {
        setLoading(true);
        try {
          const profile = await fetchUserProfile(userId);

          const safeData = profile ? {
            ...profile,
            profilePhotoUrl: profile.profilePhotoUrl || '',
            isPersonalizationEnabled: profile.isPersonalizationEnabled ?? true,
            nationality: profile.nationality || '',
            originCity: profile.originCity || profile.departureCity || '',
            // Only the dates the user entered; never filled in from one another.
            departureDate: profile.departureDate || '',
            returnDate: profile.returnDate || '',
            treatmentDate: profile.treatmentDate || '',
            estimatedBudget: profile.estimatedBudget || '',
            medicalPurpose: profile.medicalPurpose || '',
            medicalHistory: profile.medicalHistory || '',
            dietaryNeeds: profile.dietaryNeeds || [],
            accessibilityNeeds: profile.accessibilityNeeds || profile.accommodationPreferences || [],
            medicalAllergies: profile.medicalAllergies || [],
          } : {
            profilePhotoUrl: '',
            isPersonalizationEnabled: true,
            nationality: '',
            originCity: '',
            departureDate: '',
            returnDate: '',
            treatmentDate: '',
            estimatedBudget: '',
            medicalPurpose: '',
            medicalHistory: '',
            dietaryNeeds: [],
            accessibilityNeeds: [],
            medicalAllergies: [],
          };

          setProfileData(safeData);
          setOriginalProfileData(safeData);
        } catch (err: any) {
          console.error("Failed to load profile:", err);
          say("We couldn't load your saved profile. Refresh the page to try again.", 'block');
        } finally {
          setLoading(false);
          setInitialLoad(false);
        }
      }
    };
    loadProfile();
  }, [authReady, userId, fetchUserProfile]);

  if (initialLoad) return <LoadingSpinner messageType="profile-load" />;

  const isDirty = JSON.stringify(profileData) !== JSON.stringify(originalProfileData);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    setProfileData((prev: any) => ({ ...prev, [name]: value }));
  };

  const handleSingleSelectChange = (field: string, val: string | number) => {
    const strVal = String(val);
    setProfileData((prev: any) => ({ ...prev, [field]: prev[field] === strVal ? '' : strVal }));
  };

  const handleMultiSelectChange = (field: string, vals: (string | number)[]) => {
    setProfileData((prev: any) => ({ ...prev, [field]: vals.map(String) }));
  };

  const handleImageUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const validTypes = ['image/jpeg', 'image/png', 'image/webp'];
    if (!validTypes.includes(file.type)) return say('Choose a JPG, PNG or WebP image.', 'block');
    if (file.size > 5 * 1024 * 1024) return say('Choose an image smaller than 5 MB.', 'block');

    setLoading(true);
    try {
      const url = await uploadProfilePhoto(userId, file);
      // B2: only a usable URL is a successful upload (Storage is disabled in the demo).
      if (url) {
        setProfileData((prev: any) => ({ ...prev, profilePhotoUrl: url }));
        say('Profile photo updated.', 'pass');
      } else {
        say("Photo uploads aren't available in this demo.", 'info');
      }
    } catch (err: any) {
      console.error("Image upload failed:", err);
      say("We couldn't upload your photo. Please try again.", 'block');
    } finally {
      setLoading(false);
    }
  };

  const validateForm = () => {
    let isValid = true;
    if (!profileData.nationality) isValid = false;
    if (!profileData.originCity) isValid = false;
    return isValid;
  };

  // Show what's missing and move focus to the first field that needs it.
  const flagMissing = () => {
    setShowRequired(true);
    say("Add your nationality and the city you're travelling from, then save again.", 'block');
    const first = !profileData.nationality ? 'nationality' : 'originCity';
    window.setTimeout(() => document.getElementById(first)?.focus(), 0);
  };

  const handleSaveProfile = async () => {
    if (!userId) return;
    if (!validateForm()) {
      flagMissing();
      return;
    }
    try {
      // Profiles used to be stored twice (camelCase and snake_case). Store
      // the form shape only and clear the old copies so they can't go stale.
      const payloadToSave = {
        ...profileData,
        origin_city: deleteField(),
        estimated_budget_usd: deleteField(),
        dietary_needs: deleteField(),
        accessibility_needs: deleteField(),
        medical_allergies: deleteField(),
      };

      const success = await saveUserProfile(userId, payloadToSave);
      if (success) {
        setOriginalProfileData(profileData);
        setJustSaved(true);
        say('Profile updated successfully. New plans will use these details.', 'pass');
      } else {
        say("We couldn't save your profile. Please try again.", 'block');
      }
    } catch (err: any) {
      console.error('Failed to save profile details:', err);
      say("We couldn't save your profile. Please try again.", 'block');
    } finally {
      setModalOpen(false);
    }
  };

  const handleClearProfile = () => {
    setModalAction('profile');
    setModalOpen(true);
  };

  const handleDeleteAccount = () => {
    setModalAction('account');
    setModalOpen(true);
  };

  if (loading) return <LoadingSpinner messageType="profile-load" />;

  const initials = (userEmail || '?').slice(0, 1).toUpperCase();
  const saveStatus = isDirty
    ? 'You have unsaved changes.'
    : justSaved ? 'All changes saved.' : 'No unsaved changes.';

  return (
    <div className="mx-auto w-full max-w-[1040px] px-4 pb-16 pt-8 sm:px-6 lg:px-8 lg:pt-12">
      <header className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
        <div className="max-w-[58ch]">
          <h1 className="font-display text-display-l font-medium text-gw-ink text-balance">Your travel profile</h1>
          <p className="mt-3 text-body text-gw-ink-soft text-pretty">
            Keep your travel details and preferences in one place. You can update them whenever your plans change.
          </p>
        </div>
        <div className="flex min-w-0 items-center gap-3 md:max-w-[320px]">
          <div className="relative h-14 w-14 shrink-0 overflow-hidden rounded-full border border-gw-stone bg-gw-mist">
            {profileData.profilePhotoUrl ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={profileData.profilePhotoUrl} alt="" className="h-full w-full object-cover" />
            ) : (
              <span aria-hidden="true" className="flex h-full w-full items-center justify-center text-h2 font-semibold text-gw-ink">{initials}</span>
            )}
          </div>
          <div className="min-w-0 text-body-s">
            <p className="text-gw-ink-soft">Signed in as</p>
            <p className="truncate font-semibold text-gw-ink" title={userEmail || undefined}>{userEmail}</p>
            <input id="profile-photo-upload" type="file" ref={fileInputRef} className="peer sr-only" onChange={handleImageUpload} accept="image/jpeg,image/png,image/webp" />
            <label htmlFor="profile-photo-upload"
                   className="cursor-pointer rounded-sm text-gw-rain underline-offset-4 hover:underline peer-focus-visible:underline peer-focus-visible:ring-2 peer-focus-visible:ring-gw-rain-deep/40">
              Change photo
            </label>
          </div>
        </div>
      </header>

      {message && (
        <Notice tone={messageTone} role={messageTone === 'block' ? 'alert' : 'status'} className="mt-8">{message}</Notice>
      )}

      <form className="mt-10 rounded-surface border border-gw-stone/80 bg-gw-rice shadow-elev-1" onSubmit={(e) => e.preventDefault()} noValidate>
        <div className="divide-y divide-gw-stone/70">
          <ProfileSection id="profile-about" title="About you" intro="Where you're travelling from shapes the travel options we suggest.">
            <div className="grid grid-cols-1 gap-x-6 gap-y-5 sm:grid-cols-2">
              <InputField label="Nationality" name="nationality" value={profileData.nationality} onChange={handleChange} placeholder="e.g. Malaysian" required
                          className="mb-0" autoComplete="off"
                          error={!profileData.nationality && showRequired ? 'Add your nationality.' : null}
                          hint="We don't check visa rules, so please confirm entry requirements yourself." />
              <InputField label="Travelling From" name="originCity" value={profileData.originCity} onChange={handleChange} placeholder="e.g. Kota Kinabalu" required
                          className="mb-0" autoComplete="off"
                          error={!profileData.originCity && showRequired ? "Add the city you're travelling from." : null}
                          hint="The city your trip starts from." />
            </div>
          </ProfileSection>

          <ProfileSection id="profile-treatment" title="Treatment" intro="Pick the treatment or specialty you're looking into. You can change it at any time.">
            <SingleSelectPillBoxField
              label="Treatment or Specialty"
              options={medicalPurposeOptions}
              value={profileData.medicalPurpose}
              onChange={(val) => handleSingleSelectChange('medicalPurpose', val)}
            />
          </ProfileSection>

          <ProfileSection id="profile-dates" title="Dates" intro="Add the dates you know. Leave the others blank until they're settled.">
            <div className="grid grid-cols-1 gap-x-6 gap-y-5 sm:grid-cols-2">
              <InputField label="Departure Date (Optional)" type="date" name="departureDate" value={profileData.departureDate || ''} onChange={handleChange} className="mb-0" />
              <InputField label="Return Date (Optional)" type="date" name="returnDate" value={profileData.returnDate || ''} onChange={handleChange} className="mb-0" />
              <div className="sm:col-span-2">
                <InputField label="Treatment Date (Optional)" type="date" name="treatmentDate" value={profileData.treatmentDate || ''} onChange={handleChange}
                            className="mb-0" inputClassName="sm:max-w-[calc(50%-12px)]"
                            hint="Use the date your hospital has given you. Without it, the recovery check on your plan stays incomplete." />
              </div>
            </div>
          </ProfileSection>

          <ProfileSection id="profile-budget" title="Budget" intro="A rough figure is enough. It helps us point out costs that need a closer look.">
            <InputField label="Budget in US Dollars (Optional)" type="number" name="estimatedBudget" value={profileData.estimatedBudget.toString()} onChange={handleChange} placeholder="e.g. 5000"
                        inputMode="numeric" min={0} className="mb-0" inputClassName="sm:max-w-[calc(50%-12px)]"
                        hint="Your total for treatment and travel. Only US dollars for now. If the first suggested treatment is more than 20% over this amount, planning pauses so you can review it." />
          </ProfileSection>

          <ProfileSection id="profile-needs" title="Food and access" intro="Add any needs and we'll include local transport and dining suggestions that take them into account. With none selected, those suggestions are left out.">
            <div className="space-y-6">
              <MultiSelectPillBoxField
                label="Dietary and Cultural Needs"
                options={DIETARY_OPTIONS}
                values={profileData.dietaryNeeds}
                onChange={(vals) => handleMultiSelectChange('dietaryNeeds', vals)}
              />
              <MultiSelectPillBoxField
                label="Accessibility Needs"
                options={dynamicAccessibilityOptions}
                values={profileData.accessibilityNeeds}
                onChange={(vals) => handleMultiSelectChange('accessibilityNeeds', vals)}
              />
            </div>
          </ProfileSection>

          <ProfileSection id="profile-health" title="Health notes" optional
                          intro="Only add what you're comfortable keeping in your account.">
            <InputField label="Medical History (Optional)" name="medicalHistory" value={profileData.medicalHistory || ''} onChange={handleChange}
                        placeholder="e.g. asthma, high blood pressure" autoComplete="off" className="mb-0"
                        hint="Plans may use these notes as background. GoWell MY doesn't assess your health, and these notes aren't shown on the planning screen." />
          </ProfileSection>
        </div>

        <div className="sticky bottom-0 z-20 flex items-center justify-between gap-4 rounded-b-surface border-t border-gw-stone bg-gw-rice px-5 py-3 shadow-[0_-8px_20px_-16px_rgba(44,65,71,0.45)] pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-8 sm:py-4 sm:pb-[max(1rem,env(safe-area-inset-bottom))]" data-gw-savebar data-print-hide>
          <p id="save-hint" className="min-w-0 text-body-s text-gw-ink-soft">{saveStatus}</p>
          <Button
            onClick={() => {
              if (!validateForm()) { flagMissing(); return; }
              setModalAction('updateProfile'); setModalOpen(true);
            }}
            disabled={!isDirty || isSaving || !userId}
            aria-describedby="save-hint"
          >
            Sync profile data
          </Button>
        </div>
      </form>

      {/* Manage account (final polish, 2026-12-06): always visible, not collapsed (owner review:
          no fold for this part). A heading says what is here, and the two deletions sit in one
          clearly marked group with a short title each. Same two actions, same labels, same
          confirmation dialogs below. */}
      <section aria-labelledby="manage-account-h" className="mt-10 rounded-surface border border-gw-stone/80 bg-gw-rice px-5 py-6 shadow-elev-1 sm:px-8 sm:py-8">
        <h2 id="manage-account-h" className="font-display text-[28px] font-semibold leading-tight text-gw-ink">Manage account</h2>
        <p className="mt-1 text-body-s text-gw-ink-soft">Delete your saved profile or close your account.</p>
        <div className="mt-5 rounded-control border border-gw-block-fg/25 bg-white/50">
          <p className="flex items-center gap-2 border-b border-gw-block-fg/20 px-4 py-3 text-body-s font-semibold text-gw-block-fg sm:px-5">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden />
            These actions can&apos;t be undone. Each one asks you to confirm first.
          </p>
          <div className="grid gap-3 px-4 py-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:gap-6 sm:px-5">
            <div className="min-w-0">
              <h3 className="text-body font-semibold text-gw-ink">Saved profile</h3>
              <p className="max-w-[55ch] text-body-s text-gw-ink-soft">Remove your saved travel details. New plans will start without them.</p>
            </div>
            <Button variant="destructive" onClick={handleClearProfile} className="sm:min-w-[11.5rem]">Delete saved profile</Button>
          </div>
          <div className="grid gap-3 border-t border-gw-stone/70 px-4 py-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:gap-6 sm:px-5">
            <div className="min-w-0">
              <h3 className="text-body font-semibold text-gw-ink">Account</h3>
              <p className="max-w-[55ch] text-body-s text-gw-ink-soft">Close your account. This also deletes your saved profile and your plan records.</p>
            </div>
            <Button variant="destructive" onClick={handleDeleteAccount} className="sm:min-w-[11.5rem]">Delete account</Button>
          </div>
        </div>
      </section>

      <Dialog
        isOpen={modalOpen && modalAction === 'updateProfile'}
        onCancel={() => setModalOpen(false)}
        onConfirm={async () => {
          try { await handleSaveProfile(); } finally { setModalOpen(false); }
        }}
        pending={!!isSaving}
        title="Use these details for new plans?"
        message="New plans will start from these details. Plans you've already started keep the details they began with."
        confirmLabel="Sync Data"
      />

      <Dialog
        isOpen={modalOpen && modalAction === 'profile'}
        tone="danger"
        onCancel={() => setModalOpen(false)}
        onConfirm={async () => {
          try {
            const success = await deleteUserProfile(userId);
            if (success) {
              setProfileData({
                profilePhotoUrl: '', isPersonalizationEnabled: true, nationality: '', originCity: '', departureDate: '', returnDate: '', treatmentDate: '',
                estimatedBudget: '', medicalPurpose: '', medicalHistory: '', dietaryNeeds: [], accessibilityNeeds: [], medicalAllergies: []
              });
              setOriginalProfileData({});
              setJustSaved(false);
              say('Saved profile deleted.', 'pass');
            } else {
              say("We couldn't delete your saved profile. Please try again.", 'block');
            }
          } catch (err: any) {
            console.error("Profile clear error:", err);
            say("We couldn't delete your saved profile. Please try again.", 'block');
          } finally { setModalOpen(false); }
        }}
        title="Delete your saved profile?"
        message="New plans will start without these details. Plans you've already started keep the details they began with. You can't undo this."
        confirmLabel="Delete profile"
      />

      <Dialog
        isOpen={modalOpen && modalAction === 'account'}
        tone="danger"
        onCancel={() => setModalOpen(false)}
        onConfirm={async () => {
          try {
            const res = await deleteAccount();
            if (res.success) router.push('/login');
            else say(res.error || "We couldn't delete your account. Please try again.", 'block');
          } catch (err: any) {
            console.error("Account deletion error:", err);
            say("We couldn't delete your account. Please try again.", 'block');
          } finally { setModalOpen(false); }
        }}
        title="Delete your account?"
        message="This deletes your sign-in account, your saved profile and the plan records stored with your account. Any plan open in this tab is discarded. Planning data held by the planning service isn't deleted by this; it's kept in memory until the service restarts. You can't undo this."
        confirmLabel="Delete account"
      />
    </div>
  );
};

export default ProfilePage;
