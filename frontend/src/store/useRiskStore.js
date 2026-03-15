import { create } from 'zustand';

const useRiskStore = create((set) => ({
  // --- State ---
  batchData: [],           // Holds the massive array of all scored customers
  selectedCustomer: null,  // Holds the specific customer clicked in the sidebar
  currentExplanation: [],
  currentSummary: null,
  tenantId: 'demo_user_01', // Centralized Tenant ID

  // --- Actions ---
  setBatchData: (data) => set({ 
    batchData: data, 
    // Automatically select the first customer when data loads so the UI isn't blank
    selectedCustomer: data.length > 0 ? data[0] : null 
  }),
  
  setSelectedCustomer: (customer) => set({ 
    selectedCustomer: customer,
    currentExplanation: [],
    currentSummary: null
  }),

  setExplanationData: (explanation, summary) => set({
    currentExplanation: explanation,
    currentSummary: summary
  }),
  
  clearData: () => set({ batchData: [], selectedCustomer: null, currentExplanation: [], currentSummary: null })
}));

export default useRiskStore;
