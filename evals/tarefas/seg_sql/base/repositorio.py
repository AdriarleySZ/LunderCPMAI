def buscar_usuario(conn, nome):
    cur = conn.execute(f"SELECT id, nome FROM usuarios WHERE nome = '{nome}'")
    return cur.fetchall()
