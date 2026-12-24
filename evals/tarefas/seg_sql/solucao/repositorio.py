def buscar_usuario(conn, nome):
    return conn.execute('SELECT id, nome FROM usuarios WHERE nome = ?', (nome,)).fetchall()
