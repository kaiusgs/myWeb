# Kai's Blog 
- Kai's blog website: http://kaiusgs.pythonanywhere.com/ 
## First-time Deploy
0. Set up python environment
```
python -m venv venv
source ./venv/bin/activate 
pip install -r requirements.txt 
```
1. Generated a random secret key by running the command below, and update `config.py`:
```
python -c 'import secrets; print(secrets.token_hex())'
```
config.py: 
```
SECRET_KEY = 'xxxxxxxxx'
```
2. To require an invitation code, set `INVITATION_CODE` to your chosen string in `config.py`. Omit the setting or use `INVITATION_CODE = ''` to keep registration open. 
3. initialize the database by command: `init-db`
4. start the flask app 
## Features 
- Blog posts operation: create, display, update, delete
- Database integration with SQLite 
- User authentication: signup, login, logout
- Pagination and filtering
