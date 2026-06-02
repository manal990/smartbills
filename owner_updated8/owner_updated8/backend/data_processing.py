# data_processing.py
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Union
import logging
import os
from pathlib import Path
import glob
import chardet

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DataProcessor:
    """Handles all data processing and aggregation operations with external CSV support"""
    
    def __init__(self):
        """Initialize the data processor"""
        self.df = None
        self.original_df = None
        self.data_sources = []
        
    def detect_encoding(self, file_path: str) -> str:
        """
        Detect file encoding
        
        Args:
            file_path: Path to the file
            
        Returns:
            Detected encoding
        """
        try:
            with open(file_path, 'rb') as f:
                raw_data = f.read(10000)  # Read first 10KB for detection
                result = chardet.detect(raw_data)
                encoding = result['encoding']
                logger.info(f"Detected encoding for {file_path}: {encoding} with confidence {result['confidence']}")
                return encoding if encoding else 'utf-8'
        except Exception as e:
            logger.warning(f"Error detecting encoding: {e}, using utf-8")
            return 'utf-8'
    
    def load_from_folder(self, folder_path: str = 'data') -> Dict:
        """
        Load all CSV files from a folder and merge them
        
        Args:
            folder_path: Path to folder containing CSV files
            
        Returns:
            Dictionary with loading status
        """
        try:
            all_dataframes = []
            csv_files = glob.glob(os.path.join(folder_path, '*.csv'))
            
            if not csv_files:
                raise ValueError(f"No CSV files found in {folder_path}")
            
            logger.info(f"Found {len(csv_files)} CSV files: {csv_files}")
            
            for file_path in csv_files:
                try:
                    # Try different encodings
                    encodings_to_try = ['utf-8', 'latin1', 'iso-8859-1', 'cp1252', 'utf-16']
                    
                    df = None
                    for encoding in encodings_to_try:
                        try:
                            df = pd.read_csv(file_path, encoding=encoding)
                            logger.info(f"Successfully loaded {file_path} with {encoding} encoding")
                            break
                        except UnicodeDecodeError:
                            continue
                        except Exception as e:
                            logger.warning(f"Error with {encoding} encoding: {e}")
                            continue
                    
                    if df is None:
                        # Try with encoding detection
                        detected_encoding = self.detect_encoding(file_path)
                        try:
                            df = pd.read_csv(file_path, encoding=detected_encoding)
                            logger.info(f"Successfully loaded {file_path} with detected encoding: {detected_encoding}")
                        except:
                            # Last resort: use latin1 which rarely fails
                            df = pd.read_csv(file_path, encoding='latin1')
                            logger.info(f"Successfully loaded {file_path} with latin1 encoding")
                    
                    if df is not None:
                        logger.info(f"Loaded {file_path}: {len(df)} records, {len(df.columns)} columns")
                        logger.info(f"Columns found: {df.columns.tolist()}")
                        
                        # Standardize column names
                        df = self._standardize_columns(df)
                        
                        # Add source file info
                        df['source_file'] = os.path.basename(file_path)
                        
                        all_dataframes.append(df)
                        self.data_sources.append(file_path)
                    else:
                        logger.warning(f"Could not load {file_path} with any encoding")
                        
                except Exception as e:
                    logger.warning(f"Error loading {file_path}: {e}")
                    continue
            
            if not all_dataframes:
                raise ValueError("No valid data loaded from any CSV file")
            
            # Merge all dataframes
            self.df = pd.concat(all_dataframes, ignore_index=True, sort=False)
            self.original_df = self.df.copy()
            
            # Clean and process data
            self.clean_data()
            
            logger.info(f"Total data loaded: {len(self.df)} records from {len(self.data_sources)} files")
            
            return {
                'success': True,
                'total_records': len(self.df),
                'sources': self.data_sources,
                'columns': self.df.columns.tolist()
            }
            
        except Exception as e:
            logger.error(f"Error loading data: {e}")
            raise
    
    def _standardize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Standardize column names to match required format
        
        Args:
            df: Input dataframe
            
        Returns:
            Dataframe with standardized columns
        """
        # Convert all column names to lowercase for consistency
        df.columns = df.columns.str.lower()
        
        # Mapping for different dataset formats
        column_mappings = {
            # For ecommerce-data dataset
            'customerid': 'user_id',
            'invoiceno': 'transaction_id',
            'stockcode': 'item_code',
            'description': 'item_name',
            'invoicedate': 'date',
            'quantity': 'quantity',
            'unitprice': 'price',
            'country': 'country',
            
            # For sample-sales-data dataset
            'order id': 'transaction_id',
            'product': 'item_name',
            'category': 'category',
            'amount': 'price',
            'date': 'date',
            'customer name': 'user_id',
            'region': 'region',
            'sales': 'total_amount',
            'orderdate': 'date',
            'productcode': 'item_code',
            'msrp': 'price',
            
            # Common variations
            'userid': 'user_id',
            'businessid': 'business_id',
            'itemname': 'item_name',
            'totalamount': 'total_amount',
            'transactiondate': 'date',
            'purchase_date': 'date',
            'product_name': 'item_name'
        }
        
        # Rename columns if they exist
        for old_name, new_name in column_mappings.items():
            if old_name in df.columns and new_name not in df.columns:
                df.rename(columns={old_name: new_name}, inplace=True)
                logger.debug(f"Renamed column: {old_name} -> {new_name}")
        
        # If business_id doesn't exist, create from transaction or default
        if 'business_id' not in df.columns:
            if 'transaction_id' in df.columns:
                df['business_id'] = df['transaction_id'].apply(lambda x: f"BIZ_{abs(hash(str(x))) % 1000}")
            else:
                df['business_id'] = 'DEFAULT_BIZ'
        
        # If user_id doesn't exist, create from available data
        if 'user_id' not in df.columns:
            if 'customerid' in df.columns:
                df['user_id'] = df['customerid'].astype(str)
            elif 'customer name' in df.columns:
                df['user_id'] = df['customer name'].astype(str)
            else:
                df['user_id'] = df.index.map(lambda x: f"USER_{x % 100}")
        
        # If category doesn't exist, create from item_name or default
        if 'category' not in df.columns:
            if 'item_name' in df.columns:
                # Simple categorization based on keywords
                categories = {
                    'ELECTRONICS': ['computer', 'phone', 'laptop', 'tablet', 'camera', 'tv', 'radio', 'electronic'],
                    'CLOTHING': ['shirt', 'pants', 'dress', 'jacket', 'shoe', 'hat', 'clothe', 'jean'],
                    'FOOD': ['food', 'coffee', 'tea', 'snack', 'meal', 'pizza', 'burger', 'wine', 'beer'],
                    'HOME': ['furniture', 'decor', 'bed', 'sofa', 'table', 'chair', 'lamp', 'rug'],
                    'BEAUTY': ['cream', 'lotion', 'perfume', 'makeup', 'cosmetic', 'soap'],
                    'SPORTS': ['ball', 'bat', 'racket', 'gym', 'fitness', 'sport'],
                    'BOOKS': ['book', 'magazine', 'novel', 'textbook'],
                    'TOYS': ['toy', 'game', 'doll', 'lego', 'puzzle']
                }
                
                def assign_category(item_name):
                    if pd.isna(item_name):
                        return 'OTHER'
                    item_lower = str(item_name).lower()
                    for cat, keywords in categories.items():
                        if any(keyword in item_lower for keyword in keywords):
                            return cat
                    return 'OTHER'
                
                df['category'] = df['item_name'].apply(assign_category)
            else:
                df['category'] = 'GENERAL'
        
        # Ensure required columns exist with proper data types
        required_cols = ['user_id', 'business_id', 'date', 'category', 'item_name', 'price', 'quantity']
        
        for col in required_cols:
            if col not in df.columns:
                if col == 'price':
                    if 'total_amount' in df.columns and 'quantity' in df.columns:
                        df['price'] = df['total_amount'] / df['quantity']
                    elif 'total_amount' in df.columns:
                        df['price'] = df['total_amount']
                    else:
                        df['price'] = 10.0
                elif col == 'quantity':
                    if 'price' in df.columns and 'total_amount' in df.columns:
                        df['quantity'] = df['total_amount'] / df['price']
                        df['quantity'] = df['quantity'].fillna(1).astype(int)
                    else:
                        df['quantity'] = 1
                elif col == 'item_name':
                    if 'description' in df.columns:
                        df['item_name'] = df['description']
                    elif 'product' in df.columns:
                        df['item_name'] = df['product']
                    else:
                        df['item_name'] = 'Product'
                elif col == 'category':
                    df['category'] = 'GENERAL'
                elif col == 'date':
                    df['date'] = pd.Timestamp.now()
                elif col == 'user_id':
                    df['user_id'] = 'UNKNOWN_USER'
                elif col == 'business_id':
                    df['business_id'] = 'UNKNOWN_BIZ'
        
        # Clean up user_id and business_id
        df['user_id'] = df['user_id'].fillna('UNKNOWN_USER').astype(str)
        df['business_id'] = df['business_id'].fillna('UNKNOWN_BIZ').astype(str)
        
        return df
    
    def clean_data(self) -> None:
        """Clean and preprocess the data"""
        # Convert date to datetime with multiple format attempts
        def parse_date(date_val):
            if pd.isna(date_val):
                return pd.NaT
            try:
                return pd.to_datetime(date_val)
            except:
                try:
                    # Try alternative formats
                    return pd.to_datetime(date_val, format='%m/%d/%Y %H:%M', errors='coerce')
                except:
                    return pd.NaT
        
        self.df['date'] = self.df['date'].apply(parse_date)
        
        # Remove rows with invalid dates
        initial_count = len(self.df)
        self.df = self.df.dropna(subset=['date'])
        logger.info(f"Dropped {initial_count - len(self.df)} rows with invalid dates")
        
        # Convert price and quantity to numeric
        self.df['price'] = pd.to_numeric(self.df['price'], errors='coerce')
        self.df['quantity'] = pd.to_numeric(self.df['quantity'], errors='coerce')
        
        # Remove invalid values
        self.df = self.df[self.df['price'] > 0]
        self.df = self.df[self.df['quantity'] > 0]
        
        # Calculate total amount
        self.df['total_amount'] = self.df['price'] * self.df['quantity']
        
        # Extract month and year for aggregation
        self.df['month'] = self.df['date'].dt.to_period('M')
        self.df['year_month'] = self.df['date'].dt.strftime('%Y-%m')
        self.df['year'] = self.df['date'].dt.year
        self.df['month_num'] = self.df['date'].dt.month
        
        # Sort by date
        self.df = self.df.sort_values('date')
        
        logger.info(f"Data cleaning completed. Final shape: {self.df.shape}")
        logger.info(f"Date range: {self.df['date'].min()} to {self.df['date'].max()}")
        logger.info(f"Unique users: {self.df['user_id'].nunique()}")
        logger.info(f"Unique businesses: {self.df['business_id'].nunique()}")
        logger.info(f"Total revenue: ${self.df['total_amount'].sum():,.2f}")
        
    def get_user_spending_summary(self, user_id: str) -> Dict:
        """
        Get comprehensive spending summary for a user
        
        Args:
            user_id: The user identifier
            
        Returns:
            Dictionary with spending analytics
        """
        user_data = self.df[self.df['user_id'].astype(str) == str(user_id)]
        
        if user_data.empty:
            raise ValueError(f"No data found for user: {user_id}")
        
        # Total spending
        total_spending = user_data['total_amount'].sum()
        
        # Spending by category
        category_spending = user_data.groupby('category')['total_amount'].sum().to_dict()
        
        # Monthly spending trend
        monthly_spending = user_data.groupby('year_month')['total_amount'].sum().to_dict()
        
        # Average transaction value
        avg_transaction = user_data['total_amount'].mean()
        
        # Most frequent category
        most_frequent_category = user_data['category'].mode().iloc[0] if not user_data.empty else None
        
        # Top items purchased
        top_items = user_data.groupby('item_name')['quantity'].sum().nlargest(5).to_dict()
        
        # Spending trends (last 3 months vs previous 3 months)
        current_date = self.df['date'].max()
        three_months_ago = current_date - pd.DateOffset(months=3)
        six_months_ago = current_date - pd.DateOffset(months=6)
        
        recent_spending = user_data[user_data['date'] >= three_months_ago]['total_amount'].sum()
        previous_spending = user_data[(user_data['date'] >= six_months_ago) & 
                                       (user_data['date'] < three_months_ago)]['total_amount'].sum()
        
        spending_trend = "increasing" if recent_spending > previous_spending else "decreasing" if recent_spending < previous_spending else "stable"
        trend_percentage = ((recent_spending - previous_spending) / previous_spending * 100) if previous_spending > 0 else 0
        
        return {
            'user_id': user_id,
            'total_spending': round(total_spending, 2),
            'average_transaction': round(avg_transaction, 2),
            'category_breakdown': {k: round(v, 2) for k, v in category_spending.items()},
            'monthly_trend': {k: round(v, 2) for k, v in monthly_spending.items()},
            'most_frequent_category': most_frequent_category,
            'top_items': top_items,
            'spending_trend': spending_trend,
            'trend_percentage': round(trend_percentage, 2),
            'transaction_count': len(user_data)
        }
    
    def get_business_summary(self, business_id: str) -> Dict:
        """
        Get comprehensive sales summary for a business
        
        Args:
            business_id: The business identifier
            
        Returns:
            Dictionary with business analytics
        """
        business_data = self.df[self.df['business_id'].astype(str) == str(business_id)]
        
        if business_data.empty:
            raise ValueError(f"No data found for business: {business_id}")
        
        # Total revenue
        total_revenue = business_data['total_amount'].sum()
        
        # Revenue by category
        category_revenue = business_data.groupby('category')['total_amount'].sum().to_dict()
        
        # Top selling products
        top_products = business_data.groupby('item_name')['quantity'].sum().nlargest(10).to_dict()
        
        # Least performing products
        product_sales = business_data.groupby('item_name')['total_amount'].sum()
        least_products = product_sales.nsmallest(5).to_dict()
        
        # Monthly revenue trend
        monthly_revenue = business_data.groupby('year_month')['total_amount'].sum().to_dict()
        
        # Customer metrics
        unique_customers = business_data['user_id'].nunique()
        average_order_value = business_data['total_amount'].mean()
        
        # Category performance
        category_performance = {}
        for category in business_data['category'].unique():
            cat_data = business_data[business_data['category'] == category]
            category_performance[category] = {
                'revenue': round(cat_data['total_amount'].sum(), 2),
                'orders': len(cat_data),
                'avg_order_value': round(cat_data['total_amount'].mean(), 2)
            }
        
        return {
            'business_id': business_id,
            'total_revenue': round(total_revenue, 2),
            'unique_customers': unique_customers,
            'average_order_value': round(average_order_value, 2),
            'category_revenue': {k: round(v, 2) for k, v in category_revenue.items()},
            'top_products': top_products,
            'least_performing_products': least_products,
            'monthly_revenue_trend': {k: round(v, 2) for k, v in monthly_revenue.items()},
            'category_performance': category_performance,
            'total_transactions': len(business_data)
        }
    
    def get_all_users(self) -> List[str]:
        """Get list of all unique users"""
        return self.df['user_id'].astype(str).unique().tolist()
    
    def get_all_businesses(self) -> List[str]:
        """Get list of all unique businesses"""
        return self.df['business_id'].astype(str).unique().tolist()
    
    def get_user_monthly_spending_series(self, user_id: str) -> pd.Series:
        """
        Get monthly spending time series for a user
        
        Args:
            user_id: The user identifier
            
        Returns:
            Series with monthly spending
        """
        user_data = self.df[self.df['user_id'].astype(str) == str(user_id)]
        monthly_spending = user_data.groupby('year_month')['total_amount'].sum()
        
        # Ensure chronological order
        monthly_spending = monthly_spending.sort_index()
        
        return monthly_spending
    
    def get_business_monthly_revenue_series(self, business_id: str) -> pd.Series:
        """
        Get monthly revenue time series for a business
        
        Args:
            business_id: The business identifier
            
        Returns:
            Series with monthly revenue
        """
        business_data = self.df[self.df['business_id'].astype(str) == str(business_id)]
        monthly_revenue = business_data.groupby('year_month')['total_amount'].sum()
        
        # Ensure chronological order
        monthly_revenue = monthly_revenue.sort_index()
        
        return monthly_revenue