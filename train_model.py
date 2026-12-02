import glob
import csv
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import TensorDataset, DataLoader, random_split
from ncps.torch import CfC
from collections import Counter

# 1. Configuration
WINDOW_SIZE = 20
BATCH_SIZE = 64
EPOCHS = 40
LEARNING_RATE = 0.003

print("--- Liquid AI Radar Trainer (v2) ---")
csv_files = glob.glob("radar_data_*.csv")
if not csv_files:
    print("Error: No radar_data CSV files found in this directory.")
    exit()

features = []
labels = []

# 2. Load and slice data into 2-second windows
for file in csv_files:
    with open(file, 'r') as f:
        reader = csv.reader(f)
        next(reader)  # Skip header
        
        file_data = []
        for row in reader:
            if len(row) == 5:
                file_data.append([float(row[1]), float(row[2]), float(row[3]), int(row[4])])
        
        for i in range(len(file_data) - WINDOW_SIZE):
            window = file_data[i : i + WINDOW_SIZE]
            window_features = [[step[0], step[1], step[2]] for step in window]
            window_label = window[-1][3]
            features.append(window_features)
            labels.append(window_label)

# 3. Remap labels sequentially (0, 1, 2, 3...)
unique_labels = sorted(list(set(labels)))
num_classes = len(unique_labels)
label_mapping = {orig: idx for idx, orig in enumerate(unique_labels)}
mapped_labels = [label_mapping[lbl] for lbl in labels]

counts = Counter(mapped_labels)
print(f"Total sequences: {len(features)} | Samples per class: {dict(counts)}")

# 4. Calculate class weights so smaller datasets (like Falling) aren't ignored
total_samples = len(mapped_labels)
class_weights = torch.tensor(
    [total_samples / (num_classes * counts[i]) for i in range(num_classes)],
    dtype=torch.float32
)

# 5. Create 80/20 Train & Validation DataLoaders with shuffling
X_all = torch.tensor(features, dtype=torch.float32)
y_all = torch.tensor(mapped_labels, dtype=torch.long)
dataset = TensorDataset(X_all, y_all)

train_size = int(0.8 * len(dataset))
val_size = len(dataset) - train_size
train_ds, val_ds = random_split(dataset, [train_size, val_size])

train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True)
val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE, shuffle=False)

# 6. Initialize Model, Weighted Loss, and Optimizer
liquid_model = CfC(input_size=3, units=32, proj_size=num_classes)
criterion = nn.CrossEntropyLoss(weight=class_weights)
optimizer = optim.Adam(liquid_model.parameters(), lr=LEARNING_RATE)

print("\nStarting Training...")

best_val_acc = 0.0

for epoch in range(EPOCHS):
    # --- Train ---
    liquid_model.train()
    train_loss = 0.0
    for X_batch, y_batch in train_loader:
        optimizer.zero_grad()
        predictions, _ = liquid_model(X_batch)
        final_preds = predictions[:, -1, :]
        loss = criterion(final_preds, y_batch)
        loss.backward()
        optimizer.step()
        train_loss += loss.item()

    # --- Validate ---
    liquid_model.eval()
    val_correct = 0
    with torch.no_grad():
        for X_batch, y_batch in val_loader:
            predictions, _ = liquid_model(X_batch)
            final_preds = predictions[:, -1, :]
            _, predicted = torch.max(final_preds, 1)
            val_correct += (predicted == y_batch).sum().item()

    val_acc = (val_correct / val_size) * 100
    avg_loss = train_loss / len(train_loader)

    # Save only the best-performing version of the model
    if val_acc > best_val_acc:
        best_val_acc = val_acc
        torch.save(liquid_model.state_dict(), "my_trained_radar_model.pt")
        saved_flag = " <-- Saved Best"
    else:
        saved_flag = ""

    print(f"Epoch {epoch+1:02d}/{EPOCHS} | Loss: {avg_loss:.4f} | Val Acc: {val_acc:.1f}%{saved_flag}")

print(f"\nDone! Best Validation Accuracy: {best_val_acc:.1f}%")
