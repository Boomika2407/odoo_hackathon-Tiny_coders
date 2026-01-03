from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import os
import json
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///globetrotter.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'

db = SQLAlchemy(app)

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# ==================== DATABASE MODELS ====================

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    photo = db.Column(db.String(200), default='default.jpg')
    language = db.Column(db.String(20), default='en')
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    trips = db.relationship('Trip', backref='user', lazy=True, cascade='all, delete-orphan')
    saved_destinations = db.Column(db.Text, default='[]')  # JSON list

class Trip(db.Model):
    __tablename__ = 'trips'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    description = db.Column(db.Text)
    total_budget = db.Column(db.Float, default=0.0)
    cover_photo = db.Column(db.String(200), default='default_trip.jpg')
    is_public = db.Column(db.Boolean, default=False)
    public_token = db.Column(db.String(50), unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    stops = db.relationship('Stop', backref='trip', lazy=True, cascade='all, delete-orphan')

class Stop(db.Model):
    __tablename__ = 'stops'
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'), nullable=False)
    city = db.Column(db.String(100), nullable=False)
    country = db.Column(db.String(100), default='')
    arrival_date = db.Column(db.Date, nullable=False)
    departure_date = db.Column(db.Date, nullable=False)
    stop_budget = db.Column(db.Float, default=0.0)
    order_index = db.Column(db.Integer, default=0)
    activities = db.relationship('Activity', backref='stop', lazy=True, cascade='all, delete-orphan')

class Activity(db.Model):
    __tablename__ = 'activities'
    id = db.Column(db.Integer, primary_key=True)
    stop_id = db.Column(db.Integer, db.ForeignKey('stops.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    cost = db.Column(db.Float, default=0.0)
    category = db.Column(db.String(50), default='general')  # transport, stay, activities, meals, other
    scheduled_time = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# ==================== HELPER FUNCTIONS ====================

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        user = User.query.get(session['user_id'])
        if not user or not user.is_admin:
            flash('Admin access required.', 'danger')
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function

def get_current_user():
    if 'user_id' in session:
        return User.query.get(session['user_id'])
    return None

# Static destination data for recommendations
RECOMMENDED_DESTINATIONS = [
    {'name': 'Paris', 'country': 'France', 'cost_index': 'High', 'popularity': 95},
    {'name': 'Tokyo', 'country': 'Japan', 'cost_index': 'High', 'popularity': 92},
    {'name': 'Bali', 'country': 'Indonesia', 'cost_index': 'Low', 'popularity': 88},
    {'name': 'New York', 'country': 'USA', 'cost_index': 'High', 'popularity': 90},
    {'name': 'Barcelona', 'country': 'Spain', 'cost_index': 'Medium', 'popularity': 87},
    {'name': 'Bangkok', 'country': 'Thailand', 'cost_index': 'Low', 'popularity': 85},
    {'name': 'London', 'country': 'UK', 'cost_index': 'High', 'popularity': 93},
    {'name': 'Rome', 'country': 'Italy', 'cost_index': 'Medium', 'popularity': 89},
    {'name': 'Dubai', 'country': 'UAE', 'cost_index': 'High', 'popularity': 86},
    {'name': 'Lisbon', 'country': 'Portugal', 'cost_index': 'Medium', 'popularity': 84},
]

# ==================== ROUTES ====================

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('home'))
    return redirect(url_for('login'))

# ==================== AUTH ROUTES ====================

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['user_name'] = user.name
            flash(f'Welcome back, {user.name}!', 'success')
            return redirect(url_for('home'))
        else:
            flash('Invalid email or password.', 'danger')
    
    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if 'user_id' in session:
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return redirect(url_for('signup'))
        
        hashed_password = generate_password_hash(password)
        new_user = User(name=name, email=email, password=hashed_password)
        
        # Make first user admin
        if User.query.count() == 0:
            new_user.is_admin = True
        
        db.session.add(new_user)
        db.session.commit()
        
        flash('Account created successfully! Please log in.', 'success')
        return redirect(url_for('login'))
    
    return render_template('signup.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

@app.route('/forgot-password')
def forgot_password():
    return render_template('forgot_password.html')

# ==================== HOME/DASHBOARD ====================

@app.route('/home')
@login_required
def home():
    user = get_current_user()
    trips = Trip.query.filter_by(user_id=user.id).order_by(Trip.start_date.desc()).all()
    
    # Calculate upcoming trips
    today = datetime.now().date()
    upcoming_trips = [t for t in trips if t.start_date >= today]
    
    # Calculate budget highlights
    total_budget = sum([t.total_budget for t in trips])
    total_spent = 0
    for trip in trips:
        for stop in trip.stops:
            for activity in stop.activities:
                total_spent += activity.cost
    
    return render_template('home.html', 
                         user=user,
                         trips=upcoming_trips,
                         all_trips=trips,
                         recommended=RECOMMENDED_DESTINATIONS[:6],
                         total_budget=total_budget,
                         total_spent=total_spent)

# ==================== TRIP ROUTES ====================

@app.route('/trips')
@login_required
def trip_list():
    user = get_current_user()
    trips = Trip.query.filter_by(user_id=user.id).order_by(Trip.start_date.desc()).all()
    return render_template('trip_list.html', trips=trips, user=user)

@app.route('/trip/add', methods=['GET', 'POST'])
@login_required
def add_trip():
    if request.method == 'POST':
        name = request.form.get('name')
        start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
        end_date = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d').date()
        description = request.form.get('description', '')
        total_budget = float(request.form.get('total_budget', 0))
        
        # Handle file upload
        cover_photo = 'default_trip.jpg'
        if 'cover_photo' in request.files:
            file = request.files['cover_photo']
            if file and file.filename:
                filename = secure_filename(file.filename)
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                cover_photo = filename
        
        # Generate public token
        import secrets
        public_token = secrets.token_urlsafe(16)
        
        new_trip = Trip(
            user_id=session['user_id'],
            name=name,
            start_date=start_date,
            end_date=end_date,
            description=description,
            total_budget=total_budget,
            cover_photo=cover_photo,
            public_token=public_token
        )
        
        db.session.add(new_trip)
        db.session.commit()
        
        flash('Trip created successfully!', 'success')
        return redirect(url_for('trip_dashboard', trip_id=new_trip.id))
    
    return render_template('add_trip.html', user=get_current_user())

@app.route('/trip/<int:trip_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        trip.name = request.form.get('name')
        trip.start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
        trip.end_date = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d').date()
        trip.description = request.form.get('description', '')
        trip.total_budget = float(request.form.get('total_budget', 0))
        
        # Handle file upload
        if 'cover_photo' in request.files:
            file = request.files['cover_photo']
            if file and file.filename:
                filename = secure_filename(file.filename)
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                trip.cover_photo = filename
        
        db.session.commit()
        flash('Trip updated successfully!', 'success')
        return redirect(url_for('trip_dashboard', trip_id=trip.id))
    
    return render_template('edit_trip.html', trip=trip, user=get_current_user())

@app.route('/trip/<int:trip_id>/delete', methods=['POST'])
@login_required
def delete_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    db.session.delete(trip)
    db.session.commit()
    
    flash('Trip deleted successfully.', 'info')
    return redirect(url_for('trip_list'))

@app.route('/trip/<int:trip_id>/dashboard')
@login_required
def trip_dashboard(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    # Calculate budget breakdown
    total_spent = 0
    category_breakdown = {
        'transport': 0,
        'stay': 0,
        'activities': 0,
        'meals': 0,
        'other': 0
    }
    
    for stop in trip.stops:
        for activity in stop.activities:
            total_spent += activity.cost
            if activity.category in category_breakdown:
                category_breakdown[activity.category] += activity.cost
            else:
                category_breakdown['other'] += activity.cost
    
    remaining = trip.total_budget - total_spent
    
    return render_template('trip_dashboard.html',
                         trip=trip,
                         total_spent=total_spent,
                         remaining=remaining,
                         category_breakdown=category_breakdown,
                         user=get_current_user())

# ==================== STOP ROUTES ====================

@app.route('/trip/<int:trip_id>/stop/add', methods=['GET', 'POST'])
@login_required
def add_stop(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        city = request.form.get('city')
        country = request.form.get('country', '')
        arrival_date = datetime.strptime(request.form.get('arrival_date'), '%Y-%m-%d').date()
        departure_date = datetime.strptime(request.form.get('departure_date'), '%Y-%m-%d').date()
        stop_budget = float(request.form.get('stop_budget', 0))
        
        # Set order index
        max_order = db.session.query(db.func.max(Stop.order_index)).filter_by(trip_id=trip_id).scalar() or 0
        
        new_stop = Stop(
            trip_id=trip_id,
            city=city,
            country=country,
            arrival_date=arrival_date,
            departure_date=departure_date,
            stop_budget=stop_budget,
            order_index=max_order + 1
        )
        
        db.session.add(new_stop)
        db.session.commit()
        
        flash(f'Stop "{city}" added successfully!', 'success')
        return redirect(url_for('trip_dashboard', trip_id=trip_id))
    
    return render_template('add_stop.html', trip=trip, user=get_current_user())

@app.route('/stop/<int:stop_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_stop(stop_id):
    stop = Stop.query.get_or_404(stop_id)
    trip = stop.trip
    
    if trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        stop.city = request.form.get('city')
        stop.country = request.form.get('country', '')
        stop.arrival_date = datetime.strptime(request.form.get('arrival_date'), '%Y-%m-%d').date()
        stop.departure_date = datetime.strptime(request.form.get('departure_date'), '%Y-%m-%d').date()
        stop.stop_budget = float(request.form.get('stop_budget', 0))
        
        db.session.commit()
        flash('Stop updated successfully!', 'success')
        return redirect(url_for('trip_dashboard', trip_id=trip.id))
    
    return render_template('edit_stop.html', stop=stop, trip=trip, user=get_current_user())

@app.route('/stop/<int:stop_id>/delete', methods=['POST'])
@login_required
def delete_stop(stop_id):
    stop = Stop.query.get_or_404(stop_id)
    trip_id = stop.trip_id
    
    if stop.trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    db.session.delete(stop)
    db.session.commit()
    
    flash('Stop deleted successfully.', 'info')
    return redirect(url_for('trip_dashboard', trip_id=trip_id))

@app.route('/trip/<int:trip_id>/reorder-stops', methods=['POST'])
@login_required
def reorder_stops(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.user_id != session['user_id']:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403
    
    order = request.json.get('order', [])
    
    for index, stop_id in enumerate(order):
        stop = Stop.query.get(stop_id)
        if stop and stop.trip_id == trip_id:
            stop.order_index = index
    
    db.session.commit()
    return jsonify({'success': True})

# ==================== ACTIVITY ROUTES ====================

@app.route('/stop/<int:stop_id>/activity/add', methods=['GET', 'POST'])
@login_required
def add_activity(stop_id):
    stop = Stop.query.get_or_404(stop_id)
    
    if stop.trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description', '')
        cost = float(request.form.get('cost', 0))
        category = request.form.get('category', 'general')
        scheduled_time_str = request.form.get('scheduled_time')
        
        scheduled_time = None
        if scheduled_time_str:
            scheduled_time = datetime.strptime(scheduled_time_str, '%Y-%m-%dT%H:%M')
        
        new_activity = Activity(
            stop_id=stop_id,
            name=name,
            description=description,
            cost=cost,
            category=category,
            scheduled_time=scheduled_time
        )
        
        db.session.add(new_activity)
        db.session.commit()
        
        flash(f'Activity "{name}" added successfully!', 'success')
        return redirect(url_for('trip_dashboard', trip_id=stop.trip_id))
    
    return render_template('add_activity.html', stop=stop, trip=stop.trip, user=get_current_user())

@app.route('/activity/<int:activity_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_activity(activity_id):
    activity = Activity.query.get_or_404(activity_id)
    stop = activity.stop
    trip = stop.trip
    
    if trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        activity.name = request.form.get('name')
        activity.description = request.form.get('description', '')
        activity.cost = float(request.form.get('cost', 0))
        activity.category = request.form.get('category', 'general')
        
        scheduled_time_str = request.form.get('scheduled_time')
        if scheduled_time_str:
            activity.scheduled_time = datetime.strptime(scheduled_time_str, '%Y-%m-%dT%H:%M')
        
        db.session.commit()
        flash('Activity updated successfully!', 'success')
        return redirect(url_for('trip_dashboard', trip_id=trip.id))
    
    return render_template('edit_activity.html', activity=activity, stop=stop, trip=trip, user=get_current_user())

@app.route('/activity/<int:activity_id>/delete', methods=['POST'])
@login_required
def delete_activity(activity_id):
    activity = Activity.query.get_or_404(activity_id)
    trip_id = activity.stop.trip_id
    
    if activity.stop.trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    db.session.delete(activity)
    db.session.commit()
    
    flash('Activity deleted successfully.', 'info')
    return redirect(url_for('trip_dashboard', trip_id=trip_id))

# ==================== BUDGET ROUTES ====================

@app.route('/trip/<int:trip_id>/budget')
@login_required
def trip_budget(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    # Calculate detailed budget breakdown
    total_spent = 0
    category_breakdown = {
        'transport': 0,
        'stay': 0,
        'activities': 0,
        'meals': 0,
        'other': 0
    }
    
    activity_list = []
    
    for stop in trip.stops:
        for activity in stop.activities:
            total_spent += activity.cost
            if activity.category in category_breakdown:
                category_breakdown[activity.category] += activity.cost
            else:
                category_breakdown['other'] += activity.cost
            
            activity_list.append({
                'name': activity.name,
                'stop': stop.city,
                'category': activity.category,
                'cost': activity.cost
            })
    
    remaining = trip.total_budget - total_spent
    over_budget = remaining < 0
    
    return render_template('trip_budget.html',
                         trip=trip,
                         total_spent=total_spent,
                         remaining=remaining,
                         over_budget=over_budget,
                         category_breakdown=category_breakdown,
                         activity_list=activity_list,
                         user=get_current_user())

# ==================== CALENDAR/TIMELINE ROUTES ====================

@app.route('/trip/<int:trip_id>/calendar')
@login_required
def trip_calendar(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('home'))
    
    # Build timeline data
    timeline_data = []
    current_date = trip.start_date
    
    while current_date <= trip.end_date:
        day_data = {
            'date': current_date,
            'stops': [],
            'activities': []
        }
        
        # Find stops for this date
        for stop in trip.stops:
            if stop.arrival_date <= current_date <= stop.departure_date:
                day_data['stops'].append(stop)
                
                # Find activities for this stop and date
                for activity in stop.activities:
                    if activity.scheduled_time:
                        if activity.scheduled_time.date() == current_date:
                            day_data['activities'].append(activity)
                    else:
                        # If no scheduled time, show on all days of stop
                        day_data['activities'].append(activity)
        
        timeline_data.append(day_data)
        current_date += timedelta(days=1)
    
    return render_template('trip_calendar.html',
                         trip=trip,
                         timeline_data=timeline_data,
                         user=get_current_user())

# ==================== PUBLIC ITINERARY ====================

@app.route('/trip/<int:trip_id>/share', methods=['POST'])
@login_required
def share_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.user_id != session['user_id']:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403
    
    trip.is_public = not trip.is_public
    db.session.commit()
    
    return jsonify({
        'success': True,
        'is_public': trip.is_public,
        'public_url': url_for('public_trip', token=trip.public_token, _external=True) if trip.is_public else None
    })

@app.route('/public/<token>')
def public_trip(token):
    trip = Trip.query.filter_by(public_token=token, is_public=True).first_or_404()
    
    # Calculate budget info
    total_spent = 0
    for stop in trip.stops:
        for activity in stop.activities:
            total_spent += activity.cost
    
    return render_template('public_trip.html',
                         trip=trip,
                         total_spent=total_spent,
                         user=get_current_user())

@app.route('/public/<token>/copy', methods=['POST'])
@login_required
def copy_trip(token):
    original_trip = Trip.query.filter_by(public_token=token, is_public=True).first_or_404()
    
    # Create new trip
    import secrets
    new_token = secrets.token_urlsafe(16)
    
    new_trip = Trip(
        user_id=session['user_id'],
        name=f"Copy of {original_trip.name}",
        start_date=original_trip.start_date,
        end_date=original_trip.end_date,
        description=original_trip.description,
        total_budget=original_trip.total_budget,
        cover_photo=original_trip.cover_photo,
        public_token=new_token
    )
    db.session.add(new_trip)
    db.session.flush()
    
    # Copy stops and activities
    for stop in original_trip.stops:
        new_stop = Stop(
            trip_id=new_trip.id,
            city=stop.city,
            country=stop.country,
            arrival_date=stop.arrival_date,
            departure_date=stop.departure_date,
            stop_budget=stop.stop_budget,
            order_index=stop.order_index
        )
        db.session.add(new_stop)
        db.session.flush()
        
        for activity in stop.activities:
            new_activity = Activity(
                stop_id=new_stop.id,
                name=activity.name,
                description=activity.description,
                cost=activity.cost,
                category=activity.category,
                scheduled_time=activity.scheduled_time
            )
            db.session.add(new_activity)
    
    db.session.commit()
    
    flash('Trip copied successfully!', 'success')
    return redirect(url_for('trip_dashboard', trip_id=new_trip.id))

# ==================== SEARCH/EXPLORE ====================

@app.route('/explore')
@login_required
def explore():
    search_query = request.args.get('q', '').lower()
    country_filter = request.args.get('country', '')
    cost_filter = request.args.get('cost', '')
    
    destinations = RECOMMENDED_DESTINATIONS.copy()
    
    # Apply filters
    if search_query:
        destinations = [d for d in destinations if search_query in d['name'].lower() or search_query in d['country'].lower()]
    
    if country_filter:
        destinations = [d for d in destinations if d['country'] == country_filter]
    
    if cost_filter:
        destinations = [d for d in destinations if d['cost_index'] == cost_filter]
    
    # Get unique countries for filter
    all_countries = sorted(list(set([d['country'] for d in RECOMMENDED_DESTINATIONS])))
    
    # Get user's trips for "Add to Trip" functionality
    user_trips = Trip.query.filter_by(user_id=session['user_id']).all()
    
    return render_template('explore.html',
                         destinations=destinations,
                         all_countries=all_countries,
                         search_query=search_query,
                         country_filter=country_filter,
                         cost_filter=cost_filter,
                         user_trips=user_trips,
                         user=get_current_user())

@app.route('/explore/add-to-trip', methods=['POST'])
@login_required
def add_destination_to_trip():
    trip_id = request.form.get('trip_id')
    city = request.form.get('city')
    country = request.form.get('country')
    
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.user_id != session['user_id']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('explore'))
    
    # Create a new stop with default dates
    arrival_date = trip.start_date
    departure_date = trip.start_date + timedelta(days=2)
    
    max_order = db.session.query(db.func.max(Stop.order_index)).filter_by(trip_id=trip_id).scalar() or 0
    
    new_stop = Stop(
        trip_id=trip_id,
        city=city,
        country=country,
        arrival_date=arrival_date,
        departure_date=departure_date,
        stop_budget=0,
        order_index=max_order + 1
    )
    
    db.session.add(new_stop)
    db.session.commit()
    
    flash(f'{city} added to {trip.name}!', 'success')
    return redirect(url_for('explore'))

# ==================== USER SETTINGS ====================

@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    user = get_current_user()
    
    if request.method == 'POST':
        user.name = request.form.get('name')
        user.language = request.form.get('language', 'en')
        
        # Handle photo upload
        if 'photo' in request.files:
            file = request.files['photo']
            if file and file.filename:
                filename = secure_filename(file.filename)
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                user.photo = filename
        
        # Update email
        new_email = request.form.get('email')
        if new_email != user.email:
            if User.query.filter_by(email=new_email).first():
                flash('Email already in use.', 'danger')
            else:
                user.email = new_email
        
        db.session.commit()
        flash('Settings updated successfully!', 'success')
        return redirect(url_for('settings'))
    
    # Parse saved destinations
    try:
        saved_destinations = json.loads(user.saved_destinations)
    except:
        saved_destinations = []
    
    return render_template('settings.html', user=user, saved_destinations=saved_destinations)

@app.route('/settings/save-destination', methods=['POST'])
@login_required
def save_destination():
    user = get_current_user()
    destination = request.form.get('destination')
    
    try:
        saved_list = json.loads(user.saved_destinations)
    except:
        saved_list = []
    
    if destination not in saved_list:
        saved_list.append(destination)
        user.saved_destinations = json.dumps(saved_list)
        db.session.commit()
        flash(f'{destination} saved!', 'success')
    
    return redirect(url_for('settings'))

@app.route('/settings/delete-account', methods=['POST'])
@login_required
def delete_account():
    user = get_current_user()
    db.session.delete(user)
    db.session.commit()
    session.clear()
    flash('Your account has been deleted.', 'info')
    return redirect(url_for('login'))

# ==================== ADMIN DASHBOARD ====================

@app.route('/admin')
@admin_required
def admin_dashboard():
    # User stats
    total_users = User.query.count()
    total_trips = Trip.query.count()
    total_stops = Stop.query.count()
    total_activities = Activity.query.count()
    
    # Top cities
    city_counts = db.session.query(Stop.city, db.func.count(Stop.id)).group_by(Stop.city).order_by(db.func.count(Stop.id).desc()).limit(10).all()
    
    # Top activity categories
    category_counts = db.session.query(Activity.category, db.func.count(Activity.id)).group_by(Activity.category).order_by(db.func.count(Activity.id).desc()).all()
    
    # User trip counts
    user_trip_stats = db.session.query(User.name, User.email, db.func.count(Trip.id)).outerjoin(Trip).group_by(User.id).all()
    
    # Recent users
    recent_users = User.query.order_by(User.created_at.desc()).limit(10).all()
    
    # Calculate engagement (trips with activities)
    active_trips = Trip.query.join(Stop).join(Activity).distinct().count()
    engagement_rate = (active_trips / total_trips * 100) if total_trips > 0 else 0
    
    return render_template('admin_dashboard.html',
                         total_users=total_users,
                         total_trips=total_trips,
                         total_stops=total_stops,
                         total_activities=total_activities,
                         city_counts=city_counts,
                         category_counts=category_counts,
                         user_trip_stats=user_trip_stats,
                         recent_users=recent_users,
                         engagement_rate=engagement_rate,
                         user=get_current_user())

@app.route('/admin/users')
@admin_required
def admin_users():
    users = User.query.all()
    return render_template('admin_users.html', users=users, user=get_current_user())

@app.route('/admin/user/<int:user_id>/delete', methods=['POST'])
@admin_required
def admin_delete_user(user_id):
    if user_id == session['user_id']:
        flash('Cannot delete your own account from admin panel.', 'danger')
        return redirect(url_for('admin_users'))
    
    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    
    flash(f'User {user.email} deleted.', 'info')
    return redirect(url_for('admin_users'))

@app.route('/admin/user/<int:user_id>/toggle-admin', methods=['POST'])
@admin_required
def admin_toggle_admin(user_id):
    user = User.query.get_or_404(user_id)
    user.is_admin = not user.is_admin
    db.session.commit()
    
    status = "granted" if user.is_admin else "revoked"
    flash(f'Admin access {status} for {user.email}.', 'success')
    return redirect(url_for('admin_users'))

# ==================== ERROR HANDLERS ====================

@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html', user=get_current_user()), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('500.html', user=get_current_user()), 500

# ==================== INITIALIZE DATABASE ====================

with app.app_context():
    db.create_all()
    print("Database initialized successfully!")

if __name__ == '__main__':
    app.run(debug=True, port=5000)