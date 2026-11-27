def getPatronPassword(cursor, input_user):
    query = "SELECT password FROM patron WHERE email = %(username)s"
    cursor.execute(query, {'username': input_user})
    password = cursor.fetchall()
    return password

def getStaffPassword(cursor, input_user):
    query = "SELECT password FROM staff WHERE email = %(username)s"
    cursor.execute(query, {'username': input_user})
    password = cursor.fetchall()
    return password

