// frontend/types/agent.ts
export interface ChatMessage {
    id: number;
    sender: 'user' | 'agent';
    content: string;
    is_streaming?: boolean;
}

export interface StreamEvent {
    event: 'tool_start' | 'on_chat_model_stream' | 'on_chain_end' | 'error';
    name?: string;
    data?: {
        chunk?: { content: string };
        output?: any;
    };
}

export interface UserProfile {
    profilePhotoUrl?: string;
    isPersonalizationEnabled?: boolean;
    nationality: string;
    medicalPurpose: string;
    estimatedBudget: number | string;
    originCity: string;
    dietaryNeeds: string[];
    accessibilityNeeds: string[];
    medicalAllergies: string[];
    medicalHistory?: string;
}

export interface FinalProposalData {
    id?: string;
    document_title: string;
    status: string;
    total_estimated_budget_usd: number;
    currency: string;
    itinerary_details: {
        medical?: {
            hospital_name: string;
            procedure_name: string;
            estimated_cost_usd: number;
            recovery_period: string;
            surgery_date: string;
            clinical_note?: string;
        };
        flights?: {
            airline: string;
            flight_number: string;
            estimated_cost_usd: number;
            departure_time: string;
            arrival_time: string;
            origin_iata: string;
            destination_iata: string;
        };
        accommodations?: {
            hotel_name: string;
            room_type: string;
            estimated_cost_usd: number;
            location: string;
            check_in_date: string;
            check_out_date: string;
        };
    };
    localLogistics?: {
        airportPickupService: string;
        localTransportationNeeds: string[];
        specificDietaryPreferences: string[];
        localSimCardAssistance: string;
        leisureActivityInterest: string[];
    };
    disclaimer: string;
    next_steps: string[];
    timestamp?: any;
}

export interface InterruptData {
    planning_type: 'medical_plans' | 'travel_arrangements' | 'travel_logistics';
    output: any[];
}
