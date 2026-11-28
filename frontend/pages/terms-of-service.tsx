// frontend/pages/terms-of-service.tsx
import React from 'react';
import { DocumentSheet } from '../components/ui/Surface';
import { Notice } from '../components/ui/Notice';

const TermsOfServicePage: React.FC = () => {
  return (
      <div className="mx-auto w-full max-w-[880px] px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
        <DocumentSheet as="article" className="space-y-6 p-6 sm:p-10">
          <h1 className="font-display text-display-l font-medium text-gw-ink">Terms of Service</h1>
          <p className="text-body-s text-gw-ink-soft">Last updated: August 26, 2025</p>
          <Notice tone="incomplete" title="Draft, pending legal review">This page has not been reviewed by a lawyer and may change.</Notice>

          <section className="max-w-[72ch] space-y-4 text-body text-gw-ink">
            <h2 className="pt-4 text-h2 font-semibold text-gw-ink">1. Nature of the Service</h2>
            <p>
              This System is an AI-powered planning and decision-support tool. The information and recommendations provided are for informational purposes only and are designed to assist you in making informed decisions about your medical travel.
            </p>
            <p>
              <strong>The System does not provide medical advice.</strong> Always consult with a qualified healthcare professional for medical advice, diagnosis, or treatment.
            </p>

            <h2 className="pt-4 text-h2 font-semibold text-gw-ink">2. No Liability</h2>
            <p>
              The System is not liable for any medical outcomes, travel arrangements, or any other consequences resulting from the use of its recommendations. You are solely responsible for verifying the accuracy of information and for all bookings and payments made with external providers.
            </p>

            <h2 className="pt-4 text-h2 font-semibold text-gw-ink">3. User Responsibilities</h2>
            <p>
              You agree to use the System responsibly and to provide accurate and truthful information. You are solely responsible for maintaining the confidentiality of your account password.
            </p>
            <ul className="ml-5 list-disc space-y-2">
              <li>
                You must not use the System to handle emergency medical situations.
              </li>
              <li>
                You must not use the System for any illegal or unauthorized purpose.
              </li>
            </ul>

            <h2 className="pt-4 text-h2 font-semibold text-gw-ink">4. External Links</h2>
            <p>
              The System contains links to third-party websites. We have no control over, and assume no responsibility for, the content, privacy policies, or practices of any third-party sites or services.
            </p>
          </section>
        </DocumentSheet>
      </div>
  );
};

export default TermsOfServicePage;