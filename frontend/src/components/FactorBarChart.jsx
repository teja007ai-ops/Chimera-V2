import React, { useState, useEffect } from 'react';
import apiClient from '../api/apiClient';
import { 
  BarChart, 
  Bar, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer, 
  Cell, 
  ReferenceLine 
} from 'recharts';
import useRiskStore from '../store/useRiskStore';

// 1. The Translation Layer: Conversational Tooltips
const CustomTooltip = ({ active, payload }) => {
  if (active && payload && payload.length) {
    const data = payload[0].payload;
    const isRisk = data.type === 'Risk';
    const color = isRisk ? '#EF4444' : '#10B981'; // Tailwind Red-500 and Emerald-500
    
    return (
      <div style={{ 
        backgroundColor: '#ffffff', 
        border: `2px solid ${color}`, 
        padding: '12px', 
        borderRadius: '6px', 
        boxShadow: '0 4px 6px rgba(0,0,0,0.1)' 
      }}>
        <p style={{ margin: 0, fontWeight: 'bold', color: '#1F2937', fontSize: '14px' }}>
          {data.feature}
        </p>
        
        {/* ---> THE NEW VALUE DISPLAY <--- */}
        <p style={{ margin: '4px 0 8px', color: '#6B7280', fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
          Actual Value: <span style={{ color: '#111827', fontWeight: 'bold' }}>{data.value}</span>
        </p>
        
        <p style={{ margin: 0, color: '#4B5563', fontSize: '13px' }}>
          This factor <strong style={{ color }}>{isRisk ? 'increases' : 'decreases'}</strong> churn risk by <strong>{data.magnitude}%</strong>.
        </p>
      </div>
    );
  }
  return null;
};

const FactorBarChart = () => {
  const { selectedCustomer, tenantId, setExplanationData: setStoreExplanation } = useRiskStore();
  const [explanationData, setExplanationData] = useState([]);
  const [executiveSummary, setExecutiveSummary] = useState(null);
  const [fetchError, setFetchError] = useState(false);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (!selectedCustomer) return;

    let isMounted = true;
    setIsLoading(true);

    const fetchExplanation = async () => {
      try {
        setFetchError(false);
        const response = await apiClient.post('/api/explain', { 
          tenant_id: tenantId,
          row_data: selectedCustomer,
          top_drivers: selectedCustomer?.Top_Drivers || [],
          churn_probability: Number(selectedCustomer?.Churn_Risk_Probability || 0)
        });
        
        if (isMounted) {
          const topDrivers = selectedCustomer?.Top_Drivers || [];
          const summary = response.data.explanation || null;
          setExplanationData(topDrivers);
          setExecutiveSummary(summary);
          setStoreExplanation(topDrivers, summary);
          setIsLoading(false);
        }
      } catch (error) {
        console.error("SHAP Explainer Error:", error);
        if (isMounted) {
          setFetchError(true);
          setIsLoading(false);
        }
      }
    };

    fetchExplanation();

    return () => {
      isMounted = false;
    };
  }, [selectedCustomer]);

  if (!selectedCustomer) {
     return null;
  }

  if (isLoading) {
    return (
      <div className="flex flex-col items-center justify-center p-6 bg-white rounded-xl shadow-md border border-gray-200 w-full h-full min-h-[350px] text-gray-500 font-medium">
        Running AI Explainer...
      </div>
    );
  }

  if (fetchError) {
    return (
      <div className="flex flex-col items-center justify-center p-6 bg-white rounded-xl shadow-md border border-gray-200 w-full h-full min-h-[350px] text-red-500 font-bold text-sm text-center">
        Failed to load risk factors. Is the ML engine running?
      </div>
    );
  }

  if (!explanationData || explanationData.length === 0) {
    return (
      <div className="flex justify-center flex-col items-center p-6 bg-white rounded-xl shadow-md border border-gray-200 w-full h-full min-h-[350px] text-gray-400 font-bold text-sm text-center">
        No risk factors found.
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center justify-center p-6 bg-white rounded-xl shadow-md border border-gray-200 w-full h-full min-h-[350px]">
      
      {/* 2. The Jargon-Free Header */}
      <div className="text-center mb-2 w-full">
        <h3 className="text-lg font-extrabold text-gray-800 uppercase tracking-wide">
          Why Is This Happening?
        </h3>
        <p className="text-sm text-gray-500 tracking-wide mt-1">Top business factors driving this score</p>
      </div>

      {/* 3. The Dummy-Proof Legend */}
      <div className="flex justify-center space-x-8 mb-4 mt-2 w-full text-sm font-medium">
        <div className="flex items-center">
          <span className="w-3 h-3 rounded-full bg-[#10B981] mr-2 shadow-sm"></span>
          <span className="text-gray-700">Keeps Customer Safe</span>
        </div>
        <div className="flex items-center">
          <span className="w-3 h-3 rounded-full bg-[#EF4444] mr-2 shadow-sm"></span>
          <span className="text-gray-700">Increases Flight Risk</span>
        </div>
      </div>
      
      {/* 4. The LLM Executive Summary */}
      {executiveSummary && (
        <div className="w-full mb-4 p-3 bg-blue-50 border border-blue-200 rounded-lg text-sm text-blue-900 font-medium">
          <strong>AI Insight:</strong> {executiveSummary}
        </div>
      )}

      {/* 5. The Bidirectional Bar Chart */}
      <div style={{ width: '100%', height: '350px', minHeight: '350px' }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            layout="vertical"
            data={explanationData}
            margin={{ top: 20, right: 30, left: 60, bottom: 5 }}
          >
            <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#E5E7EB" />
            {/* Domain padding ensures bars don't clip the edges of the chart container */}
            <XAxis type="number" hide domain={['dataMin - 5', 'dataMax + 5']} />
            <YAxis 
              dataKey="feature" 
              type="category" 
              axisLine={false} 
              tickLine={false} 
              tick={{ fontSize: 12, fill: '#374151', fontWeight: 600 }} 
              width={140} 
            />
            <Tooltip content={<CustomTooltip />} cursor={{ fill: '#F3F4F6' }} />
            <ReferenceLine x={0} stroke="#9CA3AF" strokeWidth={2} />
            <Bar dataKey="impact" barSize={22} radius={[4, 4, 4, 4]}>
              {
                explanationData.map((entry, index) => (
                  <Cell 
                    key={`cell-${index}`} 
                    fill={entry.type === 'Risk' ? '#EF4444' : '#10B981'} 
                  />
                ))
              }
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default FactorBarChart;
