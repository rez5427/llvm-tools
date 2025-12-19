#!/usr/bin/env python3
"""
Convert CSV files to Excel format (XLSX)
Auto-converts all CSV files from the output directory specified in config.json
Usage: python3 csv_to_xlsx.py
"""

import argparse
import pandas as pd
import json
from pathlib import Path
import sys

def csv_to_xlsx(csv_file, xlsx_file=None):
    """Convert CSV file to Excel format"""
    csv_path = Path(csv_file)
    
    if not csv_path.exists():
        print(f"Error: CSV file {csv_path} does not exist")
        return False
    
    # Generate output filename if not provided
    if xlsx_file is None:
        xlsx_path = csv_path.with_suffix('.xlsx')
    else:
        xlsx_path = Path(xlsx_file)
    
    try:
        # Read CSV file
        df = pd.read_csv(csv_path)
        
        # Convert percentage columns to numeric
        for col in df.columns:
            if 'diff' in col.lower() and '%' in col:
                # Remove % sign and convert to float
                df[col] = pd.to_numeric(df[col].astype(str).str.replace('%', ''), errors='coerce')
        
        # Write to Excel with formatting
        with pd.ExcelWriter(xlsx_path, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Results')
            
            # Get the worksheet
            worksheet = writer.sheets['Results']
            
            # Auto-adjust column widths
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                
                adjusted_width = min(max_length + 2, 50)  # Cap at 50 characters
                worksheet.column_dimensions[column_letter].width = adjusted_width
            
            # Format percentage columns
            from openpyxl.styles import Font, PatternFill
            
            # Find percentage columns and format them
            for col_idx, col_name in enumerate(df.columns, 1):
                if 'diff' in col_name.lower() and '%' in col_name:
                    col_letter = worksheet.cell(row=1, column=col_idx).column_letter
                    for row in range(2, worksheet.max_row + 1):
                        cell = worksheet[f"{col_letter}{row}"]
                        if cell.value is not None:
                            cell.number_format = '0.00%'
                            # Convert the value to decimal for percentage display
                            cell.value = cell.value / 100 if isinstance(cell.value, (int, float)) else cell.value
            
            # Format header row
            header_font = Font(bold=True)
            header_fill = PatternFill(start_color='D3D3D3', end_color='D3D3D3', fill_type='solid')
            
            for cell in worksheet[1]:
                cell.font = header_font
                cell.fill = header_fill
        
        print(f"Successfully converted {csv_path} to {xlsx_path}")
        return True
        
    except Exception as e:
        print(f"Error converting CSV to Excel: {e}")
        return False

def load_config():
    """Load configuration from config.json"""
    config_file = Path(__file__).parent / "config.json"
    try:
        with open(config_file, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Error: Configuration file {config_file} not found")
        return None
    except json.JSONDecodeError as e:
        print(f"Error: Invalid configuration file format: {e}")
        return None

def convert_output_directory(output_dir):
    """Convert all CSV files in the output directory to Excel format"""
    output_path = Path(output_dir)
    
    if not output_path.exists():
        print(f"Output directory {output_path} does not exist")
        return 0
    
    # Find all CSV files recursively
    csv_files = list(output_path.rglob("*.csv"))
    
    if not csv_files:
        print(f"No CSV files found in {output_path}")
        return 0
    
    print(f"Found {len(csv_files)} CSV files to convert...")
    success_count = 0
    
    for csv_file in csv_files:
        xlsx_file = csv_file.with_suffix('.xlsx')
        print(f"Converting: {csv_file.relative_to(output_path)}")
        if csv_to_xlsx(csv_file, xlsx_file):
            success_count += 1
    
    print(f"Successfully converted {success_count}/{len(csv_files)} files")
    return success_count

def main():
    parser = argparse.ArgumentParser(description="Convert CSV files to Excel format")
    parser.add_argument("csv_file", nargs="?", help="Input CSV file path (optional)")
    parser.add_argument("xlsx_file", nargs="?", help="Output Excel file path (optional)")
    parser.add_argument("-d", "--directory", help="Convert all CSV files in specified directory")
    
    args = parser.parse_args()
    
    if args.directory:
        # Convert all CSV files in specified directory
        convert_output_directory(args.directory)
    elif args.csv_file:
        # Convert single file
        input_path = Path(args.csv_file)
        if not input_path.exists():
            print(f"Error: File {input_path} does not exist")
            sys.exit(1)
        
        if not input_path.suffix.lower() == '.csv':
            print(f"Error: {input_path} is not a CSV file")
            sys.exit(1)
        
        success = csv_to_xlsx(args.csv_file, args.xlsx_file)
        sys.exit(0 if success else 1)
    else:
        # Auto-convert from config.json output directory
        config = load_config()
        if not config:
            sys.exit(1)
        
        output_dir = config.get("output_dir", "out")
        print(f"Auto-converting CSV files from configured output directory: {output_dir}")
        
        success_count = convert_output_directory(output_dir)
        if success_count == 0:
            sys.exit(1)

if __name__ == "__main__":
    main()