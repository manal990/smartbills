# app.py
from flask import Flask, request, jsonify
from flask_cors import CORS
import logging
import os
from datetime import datetime
import pandas as pd
import joblib
import json

from data_processing import DataProcessor
from recommendation import RecommendationEngine
from prediction import PredictionEngine
from config import Config

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
CORS(app)
app.config.from_object(Config)

# Global variables for models and processors
data_processor = None
recommendation_engine = None
prediction_engine = None

# Model file paths
MODEL_DIR = 'models'
KMEANS_MODEL_PATH = os.path.join(MODEL_DIR, 'kmeans_model.pkl')
SCALER_PATH = os.path.join(MODEL_DIR, 'scaler.pkl')
USER_SEGMENTS_PATH = os.path.join(MODEL_DIR, 'user_segments.pkl')
CLUSTER_CHARACTERISTICS_PATH = os.path.join(MODEL_DIR, 'cluster_characteristics.pkl')
PREDICTION_MODELS_PATH = os.path.join(MODEL_DIR, 'prediction_models.pkl')
DATA_PROCESSOR_PATH = os.path.join(MODEL_DIR, 'data_processor.pkl')

def save_models():
    """Save all trained models to disk"""
    try:
        os.makedirs(MODEL_DIR, exist_ok=True)
        
        # Save KMeans model and scaler
        if recommendation_engine and recommendation_engine.kmeans_model:
            joblib.dump(recommendation_engine.kmeans_model, KMEANS_MODEL_PATH)
            joblib.dump(recommendation_engine.scaler, SCALER_PATH)
            joblib.dump(recommendation_engine.user_segments, USER_SEGMENTS_PATH)
            joblib.dump(recommendation_engine.cluster_characteristics, CLUSTER_CHARACTERISTICS_PATH)
            logger.info(f"✅ Saved clustering models to {MODEL_DIR}")
        
        # Save prediction models
        if prediction_engine:
            prediction_data = {
                'user_models': prediction_engine.user_models,
                'business_models': prediction_engine.business_models,
                'prediction_accuracy': prediction_engine.prediction_accuracy,
                'training_report': prediction_engine.training_report
            }
            joblib.dump(prediction_data, PREDICTION_MODELS_PATH)
            logger.info(f"✅ Saved prediction models to {MODEL_DIR}")
        
        # Save data processor state (optional, for faster loading)
        if data_processor:
            data_processor_state = {
                'df': data_processor.df,
                'data_sources': data_processor.data_sources
            }
            joblib.dump(data_processor_state, DATA_PROCESSOR_PATH)
            logger.info(f"✅ Saved data processor state to {MODEL_DIR}")
            
        return True
    except Exception as e:
        logger.error(f"Error saving models: {e}")
        return False

def load_models():
    """Load trained models from disk"""
    try:
        # Check if models exist
        if not all([os.path.exists(KMEANS_MODEL_PATH), os.path.exists(SCALER_PATH),
                   os.path.exists(USER_SEGMENTS_PATH), os.path.exists(PREDICTION_MODELS_PATH)]):
            logger.info("No saved models found. Will train new models.")
            return False
        
        # Load clustering models
        kmeans_model = joblib.load(KMEANS_MODEL_PATH)
        scaler = joblib.load(SCALER_PATH)
        user_segments = joblib.load(USER_SEGMENTS_PATH)
        cluster_characteristics = joblib.load(CLUSTER_CHARACTERISTICS_PATH)
        
        # Load prediction models
        prediction_data = joblib.load(PREDICTION_MODELS_PATH)
        
        # Load data processor state if available
        if os.path.exists(DATA_PROCESSOR_PATH):
            data_state = joblib.load(DATA_PROCESSOR_PATH)
            if data_processor:
                data_processor.df = data_state['df']
                data_processor.data_sources = data_state['data_sources']
        
        logger.info("✅ Successfully loaded saved models")
        return {
            'kmeans_model': kmeans_model,
            'scaler': scaler,
            'user_segments': user_segments,
            'cluster_characteristics': cluster_characteristics,
            'prediction_data': prediction_data
        }
        
    except Exception as e:
        logger.error(f"Error loading models: {e}")
        return False

def initialize_system(force_retrain=False):
    """Initialize all system components with loaded data"""
    global data_processor, recommendation_engine, prediction_engine
    
    try:
        # Load data from CSV files in data folder
        data_processor = DataProcessor()
        
        # Try to load saved models first
        if not force_retrain:
            loaded_models = load_models()
        
        if not force_retrain and loaded_models:
            # Load existing models
            logger.info("Loading existing models...")
            
            # Load data (still need to load data processor)
            data_processor.load_from_folder('data')
            
            # Initialize recommendation engine with saved models
            recommendation_engine = RecommendationEngine(data_processor, load_existing=False)
            recommendation_engine.kmeans_model = loaded_models['kmeans_model']
            recommendation_engine.scaler = loaded_models['scaler']
            recommendation_engine.user_segments = loaded_models['user_segments']
            recommendation_engine.cluster_characteristics = loaded_models['cluster_characteristics']
            
            # Initialize prediction engine with saved models
            prediction_engine = PredictionEngine(data_processor, load_existing=False)
            prediction_engine.user_models = loaded_models['prediction_data']['user_models']
            prediction_engine.business_models = loaded_models['prediction_data']['business_models']
            prediction_engine.prediction_accuracy = loaded_models['prediction_data']['prediction_accuracy']
            prediction_engine.training_report = loaded_models['prediction_data']['training_report']
            
            logger.info("System initialized with saved models!")
            
            # Print summary of loaded models
            print("\n" + "="*70)
            print("📊 Loaded Models Summary")
            print("="*70)
            print(f"✅ Clustering Model: {len(recommendation_engine.user_segments)} users segmented")
            print(f"✅ Customer Prediction Models: {len(prediction_engine.user_models)} models loaded")
            print(f"✅ Business Prediction Models: {len(prediction_engine.business_models)} models loaded")
            print("="*70 + "\n")
            
        else:
            # Train new models
            logger.info("Training new models...")
            data_processor.load_from_folder('data')
            
            # Initialize recommendation engine (trains automatically)
            recommendation_engine = RecommendationEngine(data_processor)
            
            # Initialize prediction engine (trains automatically)
            prediction_engine = PredictionEngine(data_processor)
            
            # Save trained models
            save_models()
            
            logger.info("System initialized with new models!")
        
        return True
        
    except Exception as e:
        logger.error(f"Failed to initialize system: {e}")
        return False

@app.route('/admin/retrain', methods=['POST'])
def retrain_models():
    """Force retrain all models"""
    global data_processor, recommendation_engine, prediction_engine
    
    try:
        logger.info("Forcing model retraining...")
        
        # Reinitialize with force retrain
        data_processor = DataProcessor()
        data_processor.load_from_folder('data')
        
        recommendation_engine = RecommendationEngine(data_processor)
        prediction_engine = PredictionEngine(data_processor)
        
        # Save newly trained models
        save_models()
        
        return jsonify({
            'success': True,
            'message': 'Models retrained successfully!'
        })
        
    except Exception as e:
        logger.error(f"Error retraining models: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/admin/models/info', methods=['GET'])
def get_models_info():
    """Get information about loaded models"""
    try:
        info = {
            'clustering_model': {
                'loaded': recommendation_engine and recommendation_engine.kmeans_model is not None,
                'n_clusters': recommendation_engine.kmeans_model.n_clusters if recommendation_engine and recommendation_engine.kmeans_model else 0,
                'n_users_segmented': len(recommendation_engine.user_segments) if recommendation_engine else 0
            },
            'prediction_models': {
                'loaded': prediction_engine is not None,
                'user_models': len(prediction_engine.user_models) if prediction_engine else 0,
                'business_models': len(prediction_engine.business_models) if prediction_engine else 0
            }
        }
        
        # Add accuracy metrics if available
        if prediction_engine and hasattr(prediction_engine, 'prediction_accuracy'):
            if 'users' in prediction_engine.prediction_accuracy:
                info['prediction_models']['user_accuracy'] = prediction_engine.prediction_accuracy['users'].get('average', {})
            if 'businesses' in prediction_engine.prediction_accuracy:
                info['prediction_models']['business_accuracy'] = prediction_engine.prediction_accuracy['businesses'].get('average', {})
        
        return jsonify({'success': True, 'models_info': info})
        
    except Exception as e:
        logger.error(f"Error getting models info: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'data_loaded': data_processor is not None and data_processor.df is not None,
        'models_loaded': recommendation_engine is not None and prediction_engine is not None
    })

@app.route('/analyze/customer', methods=['POST'])
def analyze_customer():
    """
    Analyze customer spending behavior and provide recommendations
    
    Expected JSON input:
    {
        "user_id": "USER001"
    }
    """
    try:
        data = request.get_json()
        user_id = data.get('user_id')
        
        if not user_id:
            return jsonify({'error': 'user_id is required'}), 400
        
        # Get customer analytics
        analytics = data_processor.get_user_spending_summary(user_id)
        
        # Get rule-based recommendations
        rule_recommendations = recommendation_engine.get_rule_based_recommendations(user_id)
        
        # Get ML-based recommendations
        ml_recommendations = recommendation_engine.get_ml_based_recommendations(user_id)
        
        return jsonify({
            'success': True,
            'user_id': user_id,
            'analytics': analytics,
            'recommendations': {
                'rule_based': rule_recommendations,
                'ml_based': ml_recommendations,
                'total_recommendations': len(rule_recommendations) + len(ml_recommendations)
            }
        })
        
    except ValueError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        logger.error(f"Error in customer analysis: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/predict/customer', methods=['POST'])
def predict_customer_spending():
    """
    Predict customer spending for next month
    
    Expected JSON input:
    {
        "user_id": "USER001"
    }
    """
    try:
        data = request.get_json()
        user_id = data.get('user_id')
        
        if not user_id:
            return jsonify({'error': 'user_id is required'}), 400
        
        # Get prediction
        prediction = prediction_engine.predict_user_spending(user_id)
        
        # Get historical data for context
        historical = data_processor.get_user_monthly_spending_series(user_id)
        
        return jsonify({
            'success': True,
            'user_id': user_id,
            'prediction': prediction,
            'historical_data': {
                'months': historical.index.tolist(),
                'spending': historical.values.tolist()
            },
            'confidence_score': prediction.get('confidence', 0.85)
        })
        
    except ValueError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        logger.error(f"Error in customer prediction: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/analyze/business', methods=['POST'])
def analyze_business():
    """
    Analyze business performance and provide recommendations
    
    Expected JSON input:
    {
        "business_id": "BIZ001"
    }
    """
    try:
        data = request.get_json()
        business_id = data.get('business_id')
        
        if not business_id:
            return jsonify({'error': 'business_id is required'}), 400
        
        # Get business analytics
        analytics = data_processor.get_business_summary(business_id)
        
        # Get business recommendations
        recommendations = recommendation_engine.get_business_recommendations(business_id)
        
        return jsonify({
            'success': True,
            'business_id': business_id,
            'analytics': analytics,
            'recommendations': recommendations
        })
        
    except ValueError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        logger.error(f"Error in business analysis: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/predict/business', methods=['POST'])
def predict_business_profit():
    """
    Predict business revenue and profit for next month
    
    Expected JSON input:
    {
        "business_id": "BIZ001"
    }
    """
    try:
        data = request.get_json()
        business_id = data.get('business_id')
        
        if not business_id:
            return jsonify({'error': 'business_id is required'}), 400
        
        # Get prediction
        prediction = prediction_engine.predict_business_revenue(business_id)
        
        # Get historical data for context
        historical = data_processor.get_business_monthly_revenue_series(business_id)
        
        return jsonify({
            'success': True,
            'business_id': business_id,
            'prediction': prediction,
            'historical_data': {
                'months': historical.index.tolist(),
                'revenue': historical.values.tolist()
            }
        })
        
    except ValueError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        logger.error(f"Error in business prediction: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/data/stats', methods=['GET'])
def get_data_stats():
    """Get statistics about loaded data"""
    try:
        if data_processor is None or data_processor.df is None:
            return jsonify({'error': 'No data loaded'}), 404
        
        stats = {
            'total_records': len(data_processor.df),
            'unique_users': data_processor.df['user_id'].nunique(),
            'unique_businesses': data_processor.df['business_id'].nunique(),
            'date_range': {
                'start': data_processor.df['date'].min().strftime('%Y-%m-%d'),
                'end': data_processor.df['date'].max().strftime('%Y-%m-%d')
            },
            'categories': data_processor.df['category'].unique().tolist(),
            'total_revenue': float(data_processor.df['total_amount'].sum()),
            'avg_transaction': float(data_processor.df['total_amount'].mean())
        }
        
        return jsonify({'success': True, 'statistics': stats})
        
    except Exception as e:
        logger.error(f"Error getting data stats: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/data/users', methods=['GET'])
def list_users():
    """Get list of all users"""
    try:
        users = data_processor.get_all_users()
        return jsonify({
            'success': True,
            'total_users': len(users),
            'users': users[:100]  # Limit to first 100 for performance
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/data/businesses', methods=['GET'])
def list_businesses():
    """Get list of all businesses"""
    try:
        businesses = data_processor.get_all_businesses()
        return jsonify({
            'success': True,
            'total_businesses': len(businesses),
            'businesses': businesses[:100]  # Limit to first 100
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    # Initialize system before starting server
    if initialize_system():
        app.run(
            host='0.0.0.0',
            port=5001,
            debug=True
        )
    else:
        logger.error("Failed to initialize system. Check your data files.")