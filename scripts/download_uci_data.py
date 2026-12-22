#!/usr/bin/env python3
"""
Reproducible download script for UCI Gas Turbine datasets used in TRL5 validation.

Downloads:
1. Gas Turbine CO and NOx Emission Data Set (36,733 records)
   https://archive.ics.uci.edu/dataset/551/gas+turbine+co+and+nox+emission+data+set
   
2. Combined Cycle Power Plant Data Set (9,568 records) 
   https://archive.ics.uci.edu/dataset/294/combined+cycle+power+plant

Citation:
- Kaya, H., Tüfekci, P., Gürgen, F.S. (2019). Local and Global Learning Methods for 
  Predicting Power of a Combined Gas & Steam Turbine. In: (eds) Knowledge-Based and 
  Intelligent Information & Engineering Systems. pp. 13-18.
"""
import os
import urllib.request
import zipfile
import hashlib
from pathlib import Path


def download_file(url, dest_path, expected_sha256=None):
    """Download a file with progress and optional checksum verification."""
    print(f"Downloading {url}")
    urllib.request.urlretrieve(url, dest_path)
    
    if expected_sha256:
        with open(dest_path, 'rb') as f:
            file_hash = hashlib.sha256(f.read()).hexdigest()
        if file_hash != expected_sha256:
            raise ValueError(f"Checksum mismatch for {dest_path}. Expected {expected_sha256}, got {file_hash}")
        print(f"✓ Checksum verified: {expected_sha256[:16]}...")
    
    print(f"✓ Downloaded to {dest_path}")


def download_gas_turbine_emission(data_dir):
    """Download UCI Gas Turbine CO and NOx Emission dataset."""
    print("\n=== Gas Turbine CO and NOx Emission Data Set ===")
    url = "https://archive.ics.uci.edu/static/public/551/gas+turbine+co+and+nox+emission+data+set.zip"
    zip_path = data_dir / "gas_turbine_emission.zip"
    
    download_file(url, zip_path)
    
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        zip_ref.extractall(data_dir / "gas_turbine_emission")
    
    print(f"✓ Extracted to {data_dir / 'gas_turbine_emission'}")
    os.remove(zip_path)
    print(f"✓ Removed zip file")


def download_combined_cycle_power_plant(data_dir):
    """Download UCI Combined Cycle Power Plant dataset."""
    print("\n=== Combined Cycle Power Plant Data Set ===")
    url = "https://archive.ics.uci.edu/static/public/294/combined+cycle+power+plant.zip"
    zip_path = data_dir / "combined_cycle.zip"
    
    download_file(url, zip_path)
    
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        zip_ref.extractall(data_dir / "combined_cycle")
    
    print(f"✓ Extracted to {data_dir / 'combined_cycle'}")
    os.remove(zip_path)
    print(f"✓ Removed zip file")


def main():
    """Download all UCI datasets for TRL5 validation."""
    data_dir = Path(__file__).parent.parent / "data" / "uci"
    data_dir.mkdir(parents=True, exist_ok=True)
    
    print("UCI Gas Turbine Dataset Download Script")
    print("=" * 60)
    print(f"Target directory: {data_dir.absolute()}")
    
    try:
        download_gas_turbine_emission(data_dir)
        download_combined_cycle_power_plant(data_dir)
        
        print("\n" + "=" * 60)
        print("✓ All datasets downloaded successfully!")
        print(f"\nDatasets location: {data_dir.absolute()}")
        print("\nCitations:")
        print("  - Kaya, H., Tüfekci, P., Gürgen, F.S. (2019).")
        print("    'Local and Global Learning Methods for Predicting Power'")
        print("    UCI Machine Learning Repository.")
        print("  - DOI: https://doi.org/10.24432/C5159Q (Gas Turbine)")
        print("  - DOI: https://doi.org/10.24432/C5002N (Combined Cycle)")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())
