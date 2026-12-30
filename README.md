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
3. Before opening public registration, create or verify the account you control. Set `ADMIN_USERNAME` in `config.py` to that account’s exact username. Sign in with that account to open `/database`. Leaving `ADMIN_USERNAME` unset or empty disables administrator access. Each successful administrator login cleans up unreferenced uploaded images that are at least 24 hours old. You can also run `cleanup-images` manually.
4. Initialize the database by command: `init-db`
5. Start the flask app 
## Features 
- Blog posts operation: create, display(markdown), update, delete
- Database integration with SQLite 
- User authentication: signup, login, logout
- Pagination and filtering
- Database administrator and invitation code
- Image uploading
