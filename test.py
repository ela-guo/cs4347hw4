from flask import Flask, Response, session, render_template, request, jsonify, flash, redirect, url_for
from flaskext.mysql import MySQL
from data_access import *
import datetime
import json

mysql = MySQL()
app = Flask(__name__)
app.secret_key = 'cs6400'
app.config['MYSQL_DATABASE_USER'] = 'PATRON'
app.config['MYSQL_DATABASE_PASSWORD'] = 'STAFF'
app.config['MYSQL_DATABASE_HOST'] = 'localhost'
app.config['MYSQL_DATABASE_DB'] = 'DB'
mysql.init_app(app)

# pages
@app.route('/')
@app.route('/homepage.html', methods=['GET', 'POST'])
def homepage():
    return render_template('homepage.html')

@app.route('/patronlogin.html')
def patronlogin():
    print('in patronlogin')
    return render_template('patronlogin.html')

@app.route('/stafflogin.html')
def patronlogin():
    print('in stafflogin')
    return render_template('stafflogin.html')
