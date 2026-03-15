import React from 'react';
import useRiskStore from '../store/useRiskStore';
import { User, Database } from 'lucide-react';

export default function CustomerDetailTable() {
    const { selectedCustomer } = useRiskStore();

    if (!selectedCustomer) {
        return (
            <div className="h-full w-full flex flex-col items-center justify-center text-gray-400 p-8 border-2 border-dashed border-gray-200 rounded-xl bg-gray-50">
                <User className="h-12 w-12 mb-3 opacity-20" />
                <p className="font-semibold">No Customer Selected</p>
                <p className="text-sm">Select an entity from the left sidebar to view details.</p>
            </div>
        );
    }

    // 1. Identify the Entity ID safely
    const entityId = selectedCustomer.CustomerID || selectedCustomer.customer_id || selectedCustomer.id || 'Unknown Entity';
    
    // 2. Identify the Risk Score safely
    const riskScore = Number(selectedCustomer.Churn_Risk_Probability || 0);

    // 3. Filter out system metadata keys so we only render the actual dataset features
    const IGNORE_KEYS = [
        'CustomerID', 'customer_id', 'id',
        'Churn_Risk_Probability', 'churn_probability', 
        'Churn_Explanation', 'retention_strategy',
        'Top_Drivers', 'risk_drivers', 'status', 'job_id'
    ];

    const featureKeys = Object.keys(selectedCustomer).filter(key => !IGNORE_KEYS.includes(key));

    return (
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 w-full h-full overflow-hidden flex flex-col">
            {/* Header */}
            <div className="bg-gray-50 border-b border-gray-200 px-6 py-4 flex justify-between items-center">
                <div className="flex items-center gap-3">
                    <div className="bg-indigo-100 p-2 rounded-lg text-indigo-700">
                        <User className="h-5 w-5" />
                    </div>
                    <div>
                        <h3 className="font-bold text-gray-900 text-lg">Entity ID: {entityId}</h3>
                        <span className="text-xs font-semibold uppercase tracking-wider text-gray-500">
                            Dynamic Feature View
                        </span>
                    </div>
                </div>
                <div className={`px-4 py-1.5 rounded-full text-sm font-bold border ${
                    riskScore >= 50 
                        ? 'bg-red-50 text-red-700 border-red-200' 
                        : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                }`}>
                    Risk Score: {riskScore.toFixed(1)}%
                </div>
            </div>

            {/* Dynamic Data Grid */}
            <div className="p-6 overflow-y-auto">
                <h4 className="text-sm font-bold text-gray-400 uppercase tracking-wider border-b pb-2 mb-4 flex items-center gap-2">
                    <Database className="h-4 w-4" /> Entity Attributes
                </h4>
                
                {/* Dynamically generate a responsive grid of ALL features in the dataset */}
                <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-4 gap-4">
                    {featureKeys.map((key) => {
                        const value = selectedCustomer[key];
                        // Format the string for readability (convert underscores to spaces)
                        const formattedLabel = key.replace(/_/g, ' ');
                        
                        return (
                            <div key={key} className="bg-gray-50 p-3 rounded-lg border border-gray-100">
                                <span className="block text-xs text-gray-500 font-medium uppercase tracking-wide truncate" title={formattedLabel}>
                                    {formattedLabel}
                                </span>
                                <span className="block mt-1 font-semibold text-gray-900 truncate" title={String(value)}>
                                    {value !== null && value !== undefined ? String(value) : 'N/A'}
                                </span>
                            </div>
                        );
                    })}
                </div>
            </div>
        </div>
    );
}
