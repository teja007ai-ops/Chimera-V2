import React from 'react';
import { Virtuoso } from 'react-virtuoso';
import useRiskStore from '../store/useRiskStore';

const CustomerListSidebar = () => {
  const { batchData, selectedCustomer, setSelectedCustomer } = useRiskStore();

  if (!batchData || batchData.length === 0) {
    return <div className="p-4 text-gray-500 font-semibold">No prediction data available.</div>;
  }

  return (
    <div className="h-full w-80 border-r bg-white shadow-sm flex flex-col">
      <div className="p-4 border-b bg-gray-50">
        <h2 className="font-extrabold text-lg text-gray-800">Scored Entities</h2>
        <p className="text-xs text-gray-500">{batchData.length} total records</p>
      </div>
      
      {/* The Virtualized List Container */}
      <div className="flex-1">
        <Virtuoso
          style={{ height: '100%', width: '100%' }}
          data={batchData}
          itemContent={(index, customer) => {
            const isSelected = selectedCustomer?.CustomerID === customer.CustomerID;

            return (
              <div
                className={`cursor-pointer p-3 border-b flex justify-between items-center transition-colors ${
                  isSelected ? 'bg-blue-600 text-white font-bold' : 'hover:bg-gray-100 text-gray-800'
                }`}
                onClick={() => setSelectedCustomer(customer)}
              >
                <span>{customer.CustomerID || customer.customer_id || 'N/A'}</span>
                <span className={`text-sm ${isSelected ? 'text-white' : 'text-red-500'}`}>
                  {customer.Churn_Risk_Probability !== undefined ? `${Math.round(Number(customer.Churn_Risk_Probability))}%` : 'N/A'}
                </span>
              </div>
            );
          }}
        />
      </div>
    </div>
  );
};

export default CustomerListSidebar;
