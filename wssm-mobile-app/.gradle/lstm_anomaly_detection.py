import pandas as pd
import numpy as np
from sklearn.preprocessing import MinMaxScaler
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, RepeatVector, TimeDistributed
import tensorflow as tf
import matplotlib.pyplot as plt
from datetime import datetime
import os

# Set random seeds for reproducibility
np.random.seed(42)
tf.random.set_seed(42)

# Load and preprocess the data
def load_data(file_path):
    # Read the CSV file
    df = pd.read_csv(file_path, sep=';')
    
    # Convert datetime string to datetime object
    df['datetime'] = pd.to_datetime(df['datetime'], format='%d/%m/%Y %H:%M:%S')
    
    # Sort by datetime
    df = df.sort_values('datetime')
    
    # Extract the meter reading values
    values = df['meter reading'].values.reshape(-1, 1)
    
    # Normalize the data
    scaler = MinMaxScaler()
    normalized_values = scaler.fit_transform(values)
    
    return normalized_values, scaler, df

# Create sequences for LSTM
def create_sequences(data, seq_length):
    sequences = []
    for i in range(len(data) - seq_length):
        sequence = data[i:(i + seq_length)]
        sequences.append(sequence)
    return np.array(sequences)

# Build LSTM autoencoder model
def build_model(seq_length, n_features):
    model = Sequential([
        LSTM(64, activation='relu', input_shape=(seq_length, n_features), return_sequences=True),
        LSTM(32, activation='relu', return_sequences=False),
        RepeatVector(seq_length),
        LSTM(32, activation='relu', return_sequences=True),
        LSTM(64, activation='relu', return_sequences=True),
        TimeDistributed(Dense(n_features))
    ])
    model.compile(optimizer='adam', loss='mse')
    return model

# Format anomaly details
def format_anomaly_details(row):
    return (f"Timestamp: {row['datetime'].strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Meter Reading: {row['meter_reading']:.2f}\n"
            f"Previous Reading: {row['prev_reading']:.2f}\n"
            f"Difference: {row['difference']:.2f}\n"
            f"Reconstruction Error: {row['reconstruction_error']:.6f}\n"
            f"{'-'*50}")

# Main execution
if __name__ == "__main__":
    # Parameters
    SEQUENCE_LENGTH = 24  # Consider 24 time steps as one sequence
    THRESHOLD_MULTIPLIER = 3  # Number of standard deviations for anomaly threshold
    
    # Set the correct file path
    file_path = r"c:\Users\zitou\AppData\Local\Temp\be6da0ed-a557-4b40-856d-b33b25d9424f_swm_trialA_1K.zip.swm_trialA_1K.zip\swm_trialA_1K.csv"
    
    # Check if file exists
    if not os.path.exists(file_path):
        print(f"Error: Could not find the file at {file_path}")
        print("Please make sure the file path is correct and the file exists.")
        exit(1)
    
    # Load and preprocess data
    data, scaler, df = load_data(file_path)
    
    # Create sequences
    sequences = create_sequences(data, SEQUENCE_LENGTH)
    
    # Split into train and validation sets (80-20 split)
    train_size = int(len(sequences) * 0.8)
    train_data = sequences[:train_size]
    val_data = sequences[train_size:]
    
    # Build and train the model
    model = build_model(SEQUENCE_LENGTH, 1)
    history = model.fit(
        train_data, train_data,
        epochs=50,
        batch_size=32,
        validation_data=(val_data, val_data),
        verbose=1
    )
    
    # Get reconstruction error for all sequences
    reconstructed_sequences = model.predict(sequences)
    mse = np.mean(np.square(sequences - reconstructed_sequences), axis=(1, 2))
    
    # Calculate threshold for anomaly detection
    threshold = np.mean(mse) + THRESHOLD_MULTIPLIER * np.std(mse)
    
    # Detect anomalies
    anomalies = mse > threshold
    
    # Create results DataFrame with all necessary information
    results_df = pd.DataFrame({
        'datetime': df['datetime'][SEQUENCE_LENGTH:],
        'meter_reading': df['meter reading'][SEQUENCE_LENGTH:],
        'prev_reading': df['meter reading'][SEQUENCE_LENGTH-1:-1].values,  # Previous readings
        'difference': df['diff'][SEQUENCE_LENGTH:],
        'reconstruction_error': mse,
        'is_anomaly': anomalies
    })
    
    # Filter only anomalies
    anomalies_df = results_df[results_df['is_anomaly']].copy()
    
    # Sort by reconstruction error to show most significant anomalies first
    anomalies_df = anomalies_df.sort_values('reconstruction_error', ascending=False)
    
    # Print detailed information about each anomaly
    print("\n=== DETECTED ANOMALIES ===\n")
    print(f"Total anomalies detected: {len(anomalies_df)}\n")
    print("Top anomalies (sorted by reconstruction error):")
    print("="*50)
    
    for _, row in anomalies_df.iterrows():
        print(format_anomaly_details(row))
    
    # Save anomalies to Excel file with proper formatting
    excel_file = 'water_consumption_anomalies.xlsx'
    
    # Create Excel writer
    with pd.ExcelWriter(excel_file, engine='openpyxl') as writer:
        # Convert datetime to string for better Excel compatibility
        anomalies_df['datetime'] = anomalies_df['datetime'].dt.strftime('%Y-%m-%d %H:%M:%S')
        
        # Select and rename columns for the Excel file
        excel_df = anomalies_df[[
            'datetime',
            'meter_reading',
            'prev_reading',
            'difference',
            'reconstruction_error'
        ]].copy()
        
        excel_df.columns = [
            'Timestamp',
            'Meter Reading',
            'Previous Reading',
            'Difference',
            'Anomaly Score'
        ]
        
        # Write to Excel
        excel_df.to_excel(writer, sheet_name='Anomalies', index=False)
        
        # Get the worksheet
        worksheet = writer.sheets['Anomalies']
        
        # Adjust column widths
        for idx, col in enumerate(excel_df.columns):
            max_length = max(
                excel_df[col].astype(str).apply(len).max(),
                len(col)
            )
            worksheet.column_dimensions[chr(65 + idx)].width = max_length + 2
    
    print(f"\nDetailed anomaly information has been saved to '{excel_file}'")
    
    # Create visualization
    plt.figure(figsize=(15, 7))
    plt.plot(df['datetime'][SEQUENCE_LENGTH:], mse, label='Reconstruction Error', alpha=0.5)
    plt.axhline(y=threshold, color='r', linestyle='--', label='Anomaly Threshold')
    plt.scatter(anomalies_df['datetime'], 
               anomalies_df['reconstruction_error'],
               color='red',
               label='Anomalies')
    plt.xlabel('Time')
    plt.ylabel('Reconstruction Error')
    plt.title('LSTM Anomaly Detection Results')
    plt.legend()
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig('anomaly_detection_results.png') 