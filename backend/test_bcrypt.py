import bcrypt
hashed = b'$2b$12$h2U/PHFX9gVLwe0zaI.Mae2pIheFOIjACuo4BGfHNw3as.RNUxzIO'
print(f"Match: {bcrypt.checkpw(b'change_this_immediately_after_first_login', hashed)}")
