// frontend/pages/profile/index.tsx
import React, { useState, useContext, useEffect, useRef } from 'react';
import { useRouter } from 'next/router';
import { SessionContext } from '../../contexts/SessionContext';
import LoadingSpinner from '../../components/ui/LoadingSpinner';
import InputField from '../../components/ui/InputField';
import LiquidGlassButton from '../../components/ui/LiquidGlassButton';
import SingleSelectPillBoxField from '../../components/ui/SingleSelectPillBoxField';
import MultiSelectPillBoxField from '../../components/ui/MultiSelectPillBoxField';
import LiquidGlassModal from '../../components/ui/LiquidGlassModal';
import { FaPlusCircle, FaCamera, FaToggleOn, FaToggleOff } from 'react-icons/fa';
import { deleteField } from 'firebase/firestore';

import treatmentsData from '../../../ai_service/src/data/treatments.json';
import accommodationsData from '../../../ai_service/src/data/accommodations.json';

const DIETARY_OPTIONS = [
  { value: 'Halal', label: 'Halal' },
  { value: 'Vegetarian', label: 'Vegetarian' },
  { value: 'Vegan', label: 'Vegan' },
  { value: 'Gluten-Free', label: 'Gluten-Free' },
  { value: 'No Seafood', label: 'No Seafood' },
  { value: 'No Restrictions', label: 'No Restrictions' }
];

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
  const [initialLoad, setInitialLoad] = useState<boolean>(true);

  const specialties = Array.from(
    new Set(treatmentsData.flatMap(t => t.associated_specialties))
  ).map(s => ({ value: s, label: s }));
  const treatments = treatmentsData.map(t => ({ value: t.name, label: t.name }));
  const medicalPurposeOptions = [...specialties, ...treatments];

  const dynamicAccessibilityOptions = Array.from(new Set(
    accommodationsData.flatMap(c => c.accommodations.flatMap(a => a.accessibility_features))
  )).map(f => ({ value: f, label: f }));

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
          setMessage('Error fetching profile: ' + err.message);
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
    if (!validTypes.includes(file.type)) return setMessage('Invalid file type.');
    if (file.size > 5 * 1024 * 1024) return setMessage('File too large.');

    setLoading(true);
    try {
      const url = await uploadProfilePhoto(userId, file);
      // B2: only a usable URL is a successful upload (Storage is disabled in the demo).
      if (url) {
        setProfileData((prev: any) => ({ ...prev, profilePhotoUrl: url }));
        setMessage('Profile photo updated.');
      } else {
        setMessage('Profile photo upload is not available in this demo.');
      }
    } catch (err: any) {
      console.error("Image upload failed:", err);
      setMessage('Error uploading photo: ' + err.message);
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

  const handleSaveProfile = async () => {
    if (!userId) return;
    if (!validateForm()) {
      setMessage('Please fill in required fields (Nationality, Departure City).');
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
        setMessage('Profile updated successfully! System context synced.');
      } else {
        setMessage('Failed to update profile.');
      }
    } catch (err: any) {
      console.error('Failed to save profile details:', err);
      setMessage('Failed to update profile.');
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

  return (
    <div className="w-full max-w-5xl mx-auto p-4 sm:p-8 animate-in fade-in slide-in-from-bottom-4 duration-700">
      <div className="bg-gray-900/60 backdrop-filter backdrop-blur-xl
          rounded-3xl p-8 sm:p-12 border border-white/10 shadow-2xl transition-all duration-300 w-full relative overflow-hidden">
        
        <div className="absolute top-0 right-0 w-64 h-64 bg-emerald-500/10 rounded-full blur-[80px] -mr-20 -mt-20 pointer-events-none"></div>

        <div className="text-center mb-10 relative z-10">
          <h2 className="text-3xl sm:text-5xl font-black text-transparent bg-clip-text bg-gradient-to-r from-emerald-400 to-teal-200 tracking-tight leading-tight">Master Profile</h2>
          <p className="text-gray-400 mt-3 text-sm sm:text-base font-light tracking-wide uppercase">Core Context for Agentic Planning</p>
        </div>

        <form className="space-y-8 relative z-10" onSubmit={(e) => e.preventDefault()}>
          <div className="flex flex-col items-center space-y-4">
            <div className="relative w-28 h-28 sm:w-32 sm:h-32 rounded-full overflow-hidden border-4 border-emerald-500/30 shadow-[0_0_20px_rgba(16,185,129,0.2)] group">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={profileData.profilePhotoUrl || "https://placehold.co/128x128/052e16/10b981?text=AI"}
                alt="Profile"
                className="w-full h-full object-cover transition-transform duration-500 transform group-hover:scale-110"
              />
              <label
                htmlFor="profile-photo-upload"
                className="absolute inset-0 bg-black/60 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity duration-300 cursor-pointer"
              >
                <FaCamera className="text-white text-2xl" />
              </label>
              <input
                id="profile-photo-upload"
                type="file"
                ref={fileInputRef}
                style={{ display: 'none' }}
                onChange={handleImageUpload}
                accept="image/*"
              />
              <div className="absolute bottom-0 right-0 transform translate-x-1/4 translate-y-1/4 text-emerald-400 text-2xl pointer-events-none">
                <FaPlusCircle />
              </div>
            </div>
            <p className="text-gray-300 text-sm font-mono bg-black/30 px-4 py-1 rounded-full border border-white/5">{userEmail}</p>

            <div className="flex items-center space-x-3 mt-4 bg-gray-800/80 px-6 py-2 rounded-full border border-emerald-500/20 shadow-inner">
              <span className="text-xs tracking-wider text-gray-300 uppercase font-bold">Auto-Personalization</span>
              <button
                type="button"
                onClick={() => setProfileData((prev: any) => ({...prev, isPersonalizationEnabled: !prev.isPersonalizationEnabled}))}
                className={`text-2xl transition-colors duration-300 ${profileData.isPersonalizationEnabled ? 'text-emerald-400 drop-shadow-[0_0_5px_rgba(16,185,129,0.8)]' : 'text-gray-600'}`}
              >
                {profileData.isPersonalizationEnabled ? <FaToggleOn /> : <FaToggleOff />}
              </button>
            </div>
          </div>

          <div className={`transition-all duration-500 ${profileData.isPersonalizationEnabled ? 'opacity-100' : 'opacity-40 grayscale-[50%] pointer-events-none'}`}>
            
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 bg-black/20 p-6 rounded-2xl border border-white/5">
              <InputField label="Nationality (this planner does not check visa rules; confirm them yourself)" name="nationality" value={profileData.nationality} onChange={handleChange} placeholder="e.g., Malaysian" />
              <InputField label="Departure City (For Flights)" name="originCity" value={profileData.originCity} onChange={handleChange} placeholder="e.g., Kuala Lumpur" />
              <InputField label="Departure Date (Optional)" type="date" name="departureDate" value={profileData.departureDate || ''} onChange={handleChange} />
              <InputField label="Return Date (Optional)" type="date" name="returnDate" value={profileData.returnDate || ''} onChange={handleChange} />
              <InputField label="Treatment Date (Optional, as confirmed by your hospital)" type="date" name="treatmentDate" value={profileData.treatmentDate || ''} onChange={handleChange} />
              <InputField label="Target Budget (USD) (Optional)" type="number" name="estimatedBudget" value={profileData.estimatedBudget.toString()} onChange={handleChange} placeholder="e.g., 5000" />
              <InputField label="General Medical History" name="medicalHistory" value={profileData.medicalHistory || ''} onChange={handleChange} placeholder="e.g., Asthma, Hypertension" />
            </div>

            <div className="mt-8 space-y-6">
              <div className="bg-black/20 p-6 rounded-2xl border border-white/5">
                <h3 className="block text-emerald-400 text-sm font-black tracking-widest uppercase mb-4">Dietary & Cultural Needs</h3>
                <div className="max-h-48 overflow-y-auto pr-2 custom-scrollbar">
                  <MultiSelectPillBoxField
                    options={DIETARY_OPTIONS}
                    values={profileData.dietaryNeeds}
                    onChange={(vals) => handleMultiSelectChange('dietaryNeeds', vals)}
                  />
                </div>
              </div>

              <div className="bg-black/20 p-6 rounded-2xl border border-white/5">
                <h3 className="block text-emerald-400 text-sm font-black tracking-widest uppercase mb-4">Physical & Accessibility Needs</h3>
                <div className="max-h-48 overflow-y-auto pr-2 custom-scrollbar">
                  <MultiSelectPillBoxField
                    options={dynamicAccessibilityOptions} 
                    values={profileData.accessibilityNeeds}
                    onChange={(vals) => handleMultiSelectChange('accessibilityNeeds', vals)}
                  />
                </div>
              </div>

              <div className="bg-black/20 p-6 rounded-2xl border border-white/5">
                <h3 className="block text-blue-400 text-sm font-black tracking-widest uppercase mb-4">Preferred Medical Purpose</h3>
                <div className="max-h-48 overflow-y-auto pr-2 custom-scrollbar">
                  <SingleSelectPillBoxField
                    options={medicalPurposeOptions}
                    value={profileData.medicalPurpose}
                    onChange={(val) => handleSingleSelectChange('medicalPurpose', val)}
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row gap-4 pt-6 mt-8 border-t border-white/10">
            <LiquidGlassButton
              type="button"
              onClick={() => { setModalAction('updateProfile'); setModalOpen(true); }}
              className={`flex-1 font-bold tracking-widest uppercase py-4 ${isDirty && userId ? 'bg-emerald-600/80 hover:bg-emerald-500/80 text-white border-emerald-400/50' : 'bg-gray-800 text-gray-500 cursor-not-allowed border-gray-700'}`}
              disabled={!isDirty || isSaving || !userId}
            >
              Sync Profile Data
            </LiquidGlassButton>

            <LiquidGlassButton
              type="button"
              onClick={handleClearProfile}
              className="flex-1 bg-red-900/40 hover:bg-red-800/60 text-red-200 border-red-500/30 font-bold tracking-widest uppercase py-4 transition-all"
            >
              Wipe Memory
            </LiquidGlassButton>
          </div>
          
          <div className="mt-4">
            <LiquidGlassButton
              type="button"
              onClick={handleDeleteAccount}
              className="w-full bg-red-950/20 hover:bg-red-900/40 text-red-500/80 border border-red-900/30 font-bold tracking-widest uppercase py-3 transition-all"
            >
              Terminate Account
            </LiquidGlassButton>
          </div>

        </form>

        {message && (
          <div className={`mt-6 p-4 rounded-xl text-center text-sm font-bold tracking-wide animate-in zoom-in duration-300 border ${message.includes('success') ? 'bg-emerald-900/30 text-emerald-400 border-emerald-500/30' : 'bg-red-900/30 text-red-400 border-red-500/30'}`}>
            {message}
          </div>
        )}

        <LiquidGlassModal
          isOpen={modalOpen && modalAction === 'updateProfile'}
          onCancel={() => setModalOpen(false)}
          onConfirm={async () => {
            try { await handleSaveProfile(); } finally { setModalOpen(false); }
          }}
          title="Sync Profile to AI Engine"
          message="Updating this profile will permanently alter how the AI generates future travel, medical, and logistics plans for you. Proceed?"
          variant="warning"
          confirmLabel="Sync Data"
        />

        <LiquidGlassModal
          isOpen={modalOpen && modalAction === 'profile'}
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
                setMessage('System memory wiped successfully.');
              } else {
                setMessage('Failed to clear profile.');
              }
            } catch (err: any) {
              console.error("Profile clear error:", err);
              setMessage('Failed to clear profile.');
            } finally { setModalOpen(false); }
          }}
          title="Wipe System Memory"
          message="This deletes your saved profile. New plans start without it; plans already started keep the details they were given. This cannot be undone."
          variant="danger"
          confirmLabel="Wipe"
        />

        <LiquidGlassModal
          isOpen={modalOpen && modalAction === 'account'}
          onCancel={() => setModalOpen(false)}
          onConfirm={async () => {
            try {
              const res = await deleteAccount();
              if (res.success) router.push('/login');
              else setMessage(res.error || 'Failed to delete account.');
            } catch (err: any) {
              console.error("Account deletion error:", err);
              setMessage('Failed to delete account.');
            } finally { setModalOpen(false); }
          }}
          title="Terminate Account"
          message="This deletes your sign-in account, your saved profile and the plan-session records stored for your account, and discards any plan open in this browser tab. Planning data held by the planning service is not deleted by this action; it is kept in memory until the service restarts. This cannot be undone."
          variant="danger"
          confirmLabel="Terminate"
        />
      </div>
    </div>
  );
};

export default ProfilePage;