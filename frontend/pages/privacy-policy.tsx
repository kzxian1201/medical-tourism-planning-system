// frontend/pages/privacy-policy.tsx
import React from 'react';
import { DocumentSheet } from '../components/ui/Surface';
import { Notice } from '../components/ui/Notice';

const PrivacyPolicyPage: React.FC = () => {
  return (
      <div className="mx-auto w-full max-w-[880px] px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
        <DocumentSheet as="article" className="space-y-6 p-6 sm:p-10">
          <h1 className="font-display text-display-l font-medium text-gw-ink">Privacy Policy</h1>
          <p className="text-body-s text-gw-ink-soft">Last updated: August 26, 2025</p>
          <Notice tone="incomplete" title="Draft, pending legal review">This page has not been reviewed by a lawyer and may change.</Notice>

          <section className="max-w-[72ch] space-y-4 text-body text-gw-ink">
            <p>
              This Privacy Policy describes how your personal and health information is collected, used, and disclosed by our AI-based medical tourism planning system (the “System”). We are committed to protecting your privacy and ensuring the confidentiality of your personal data.
            </p>

            <h2 className="pt-4 text-h2 font-semibold text-gw-ink">1. Information We Collect</h2>
            <p>
              To provide personalized recommendations and planning, we collect the following types of information, with your explicit consent:
            </p>
            <ul className="ml-5 list-disc space-y-2">
              <li>
                <strong>Personal Information:</strong> Your email address (for account creation), and optionally, your name, nationality, and contact details.
              </li>
              <li>
                <strong>Health and Travel Preferences:</strong> Details you provide such as medical history, procedure requirements, budget, and accommodation needs.
              </li>
            </ul>

            <h2 className="pt-4 text-h2 font-semibold text-gw-ink">2. How We Use Your Information</h2>
            <ul className="ml-5 list-disc space-y-2">
              <li>
                To power the Agentic AI engine to create customized medical travel plans.
              </li>
              <li>
                To process and refine flight, hotel, and logistical recommendations.
              </li>
              <li>
                Communicate with you regarding your account and plans.
              </li>
              <li>
                Maintain the security and integrity of the System.
              </li>
            </ul>

            <h2 className="pt-4 text-h2 font-semibold text-gw-ink">3. Data Sharing and Disclosure</h2>
            <p>
              We do not share your personal health information with third parties without your direct consent. Our system may provide you with links to external, reputable websites (e.g., hospitals, airlines). By clicking on these links, you will be subject to the privacy policies of those external sites. We are not responsible for the privacy practices of external websites.
            </p>

            <h2 className="pt-4 text-h2 font-semibold text-gw-ink">4. Data Security</h2>
            <p>
              We use secure Firebase services to store your data. While we strive to protect your personal information, no method of transmission over the Internet is 100% secure.
            </p>

            <h2 className="pt-4 text-h2 font-semibold text-gw-ink">5. Your Rights</h2>
            <p>
              You have the right to access, update, and delete your personal information and account at any time. You can manage this through your profile settings.
            </p>
          </section>
        </DocumentSheet>
      </div>
  );
};

export default PrivacyPolicyPage;