import pandas as pd

def flawless_alignment(ibm_path='ibm_telco.csv', saas_path='saas_train.csv'):
    print("🚀 Booting up Chimera V2 Strict Alignment...\n")

    ibm_df = pd.read_csv("D:/Project/Telco_customer_churn.csv")
    saas_df = pd.read_csv("D:/Project/train.csv")

    # 1. Standardize targets
    ibm_df['Churn Value'] = ibm_df['Churn Value'].astype(int)
    # If SaaS 'Churn' is Yes/No string, uncomment below:
    # saas_df['Churn'] = saas_df['Churn'].apply(lambda x: 1 if str(x).strip().lower() == 'yes' else 0)

    # 2. Create the distinct buckets
    ibm_churners = ibm_df[ibm_df['Churn Value'] == 1]
    ibm_retained = ibm_df[ibm_df['Churn Value'] == 0]

    saas_churners = saas_df[saas_df['Churn'] == 1]
    saas_retained = saas_df[saas_df['Churn'] == 0]

    # 3. Find the exact matching limits
    n_churners = min(len(ibm_churners), len(saas_churners))
    n_retained = min(len(ibm_retained), len(saas_retained))

    print(f"Aligning exactly {n_churners} Churned profiles...")
    print(f"Aligning exactly {n_retained} Retained profiles...\n")

    # 4. Sample and Rebuild
    ibm_perfect = pd.concat([
        ibm_churners.head(n_churners), 
        ibm_retained.head(n_retained)
    ]).sample(frac=1, random_state=42).reset_index(drop=True) # Shuffle it

    saas_perfect = pd.concat([
        saas_churners.head(n_churners), 
        saas_retained.head(n_retained)
    ]).sample(frac=1, random_state=42).reset_index(drop=True) # Shuffle with same seed!

    # 5. Final validation before merge
    mismatches = (ibm_perfect['Churn Value'] != saas_perfect['Churn']).sum()
    print(f"Target Alignment Check: Found {mismatches} mismatches.")

    if mismatches == 0:
        # Drop redundant columns
        cols_to_drop = ['Customer_ID', 'Churn', 'Account_Age_Days'] 
        saas_clean = saas_perfect.drop(columns=[c for c in cols_to_drop if c in saas_perfect.columns])
        
        # Merge
        chimera_master_df = pd.concat([ibm_perfect, saas_clean], axis=1)
        
        # Drop rows where 'Last_Support_Ticket' is missing just to be safe for the NLP
        chimera_master_df = chimera_master_df.dropna(subset=['Last_Support_Ticket'])

        print(f"\n✅ Perfect Merge Successful! Final Dataset Shape: {chimera_master_df.shape}")
        chimera_master_df.to_csv('chimera_master_dataset.csv', index=False)
        print("Golden Record saved to 'chimera_master_dataset.csv'")
    else:
        print("❌ Alignment failed. Do not merge.")

# Execute
if __name__ == "__main__":
    flawless_alignment()