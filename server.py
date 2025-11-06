import socket   # libreria que permite la creacion y gestion de sockets(los puntos finales de comunicacion)   
import threading  # para programacion multihilo. El servidor utilizara un hilo de ejecucion separado para manejar la comunicacion con cada cliente 
import sys       # importa el modulo del sistema 
import time

class SalidaTest(Exception):
    """Excepción usada solo para forzar la salida durante el testing."""
    pass  

# Variables globales
sockets_clientes = []  # lista global que almacenara los objetos socket de todos los clientes que se conectan exitosamente.
clientes_lock = threading.Lock()  # objeto Lock del modulo threating. Se utiliza para proteger la lista socket_clientes de ser modificada simultaneamente
                                  # por varios hilos previniendo las condiciones de carrera. 

def main():
    global sockets_clientes # para utilizar la variable global socket_clientes dentro de la funcion.
    global clientes_lock    # para utilizar la variable global client_lock dentro de la funcion.

    host = '127.0.0.1'  # direccion ip del servidor (localhost) 
    port = 3000         # puerto donde el servidor escuchara las conexiones entrantes.

    '''Crea el objeto socket principal del servidor.
    socket.AF_INET: espesifica que utilizara direcciones ip IPV4.
    socket.SOCK_STREAM: espesifica que utilizara el protocolo TCP (orientado a conexion)'''    

    socket_servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  
    socket_servidor.bind((host,port))  # cosntruye el socket del servidor con la direccion ip(localhost) y el puerto 3000

    socket_servidor.listen(5)  # pone el socket en el modo escucha con una tamaño maximo de cola de conexiones de 5

    socket_servidor.settimeout(1.0)  # establece un tiempo de espera de 1 seg para las operaciones bloqueantes de socket para el metodo accept()
                                     # evita que el servidor se quede bloqueado indefinidamente esperando una conexion.

    print(f"Servidor escuchando en {host}:{port}")

    # bucle de aceptacion y manejo de clientes.

    try:
        while True:
            try:
                ''' socket_servidor.accept() espera que un cliente se conecte. Una ves se conecta se obtine dos valores
                conex: es el nuevo socket de conexion con el cliente.
                direc: la direccion ip y el puerto del cliente.
                '''
                conex, direc = socket_servidor.accept()  
                                                         
                print(f"Se ha conectado el cliente desde {direc[0]}:{direc[1]}")

                with clientes_lock: # adquiere la llave. Esto bloquea la ejecucion para cualquier otro hilo que intente adquirirlo, garantizando un acceso seguro a la lista de clientes
                    sockets_clientes.append(conex)  # agrega el nuevo socket de conexion (conex) a la lista global sockets_clientes.

                ''' Crea un nuevo hilo de ejecucion con threading.Thread.
                target=manejo_de_cliente : indica que la funcion manejo de cliente debe ser ejecutada por el nuevo hilo.
                args=(conex,direc): pasa el socket de conexion y la direccion del cliente como argumentos a la funcion menejo_de_cliente.
                '''
                thread = threading.Thread(target=manejo_de_cliente, args=(conex,direc)) 

                thread.daemon = True  # marca el hilo como demonio. Cuando el hilo principal finalice, todos los hilos demonios seran terminados automaticamente

                thread.start() # inica la ejecucion del nuevo hilo permitiendo que el servidor maneje las comunicaciones de ese cliente concurrentemente
                               # mientras el hilo principal vuelve a accept()

            except socket.timeout:
                pass
            except SalidaTest:
                 raise
            except Exception as e:
                print(f"Error inesperado en el servidor principal: {e}")
            
    except KeyboardInterrupt:
                print("Servidor detenido por el usuario (Ctrl + C)")
    except Exception as e:
                print(f"Error inesperado en el servidor principal: {e}")
    finally:
                print("Cerrando sockets de clientes.....")
                with clientes_lock:  # adquiere la llave para acceder a la lista de sockets de forma segura.
                    for s in list(sockets_clientes):  # itera sobre una copia de la lista de sockets
                        remover_cliente(s)  # llama a la funcion remover_cliente para cerrar el socket de cada cliente y limpiar el recurso.


def manejo_de_cliente(conex, direc):
    """
    Función que se ejecuta en un hilo separado para manejar la comunicación
    con un cliente específico.
    conex: es el objeto socket de conexion con ese cliente en espesifico. Se utiliza para enviar y recibir datos.
    direc: una tupla que contiene la direccion ip y el puerto del cliente ((IP, puerto))
    """
    
    print(f"Hilo de manejo de cliente iniciado para {direc[0]}:{direc[1]}")

    # bucle principal de recepcion de datos.
    try:
        while True:  
            
            datos = conex.recv(1024) # aqui el hilo bloquea su ejecucion esperando que lleguen datos del cliente
                                     # cuando llegan lee un maximo de 1024 bytes.

            if not datos:  
                print(f"Cliente en {direc[0]}:{direc[1]} se ha desconectado.")
                break

            mensaje = datos.decode('utf-8').strip()  # si llegaron datos se decodifica a una cadena de texto y se guarda en una variable

            # 🟢 CÓDIGO MÍNIMO PARA VALIDAR (GREEN)
            if not mensaje:
                 print(f"Mensaje vacio recibido de {direc[0]}:{direc[1]}. Ignorando")
                 continue

            mensaje_para_broadcast = f"[{direc[0]}:{direc[1]}] {mensaje}\n" # formato final del mensaje que sera enviado a todos los demas clientes.

            Broadcast_mensajes(mensaje_para_broadcast.encode('utf-8'), conex) # llama a la funcion Broadcast_mensajes que se encarga de
                                                                              # 1. Recibir el mensaje
                                                                              # 2. Recorrer la lista global de clientes
                                                                              # 3. Enviar mensajes a todos los sockets exepto al remitente.

    except (ConnectionResetError, BrokenPipeError) as e:
        print(f"Cliente {direc[0]}:{direc[1]} se desconectó abruptamente: {e}")
    except Exception as e:
        print(f"Error inesperado con el cliente {direc[0]}:{direc[1]}: {e}")
    finally:
        remover_cliente(conex) 

def Broadcast_mensajes(bytes_mensajes, socket_envio):

    '''Esta funcion es la encargada de recibir el mensaje del cliente
    y difundir dicho mensaje a los demas clientes que esta conectados y estan en la lista
    global de clientes
    '''

    global sockets_clientes
    global clientes_lock

    clientes_para_enviar = []  # lista temporal para almacenar los clientes conectados

    with clientes_lock: # adquiere la lllave para acceder a la lista y copiar a la lista temporal
        clientes_para_enviar = list(sockets_clientes)  # copia la lista sockets_clientes a la lista temporal
    
    for socket_cliente in clientes_para_enviar:  # itera sobre la lista de sockets de clientes activos
        if socket_cliente != socket_envio:  # condicion que excluye al remitente
            try:
                socket_cliente.send(bytes_mensajes) # envia los mensaje a traves de los sockets de cada cliente
            except (BrokenPipeError, ConnectionResetError, OSError) as e:
                print(f"Error al enviar mensaje a {socket_cliente.getpeername()}: {e}")
                remover_cliente(socket_cliente)
            except Exception as e:
                print(f"Error inesperado al enviar mensaje a {socket_cliente.getpeername()}: {e}")
                remover_cliente(socket_cliente)

def remover_cliente(socket_cliente):
    global sockets_clientes
    global clientes_lock

    try:
        nombre_cliente = socket_cliente.getpeername() # se obtiene la direccion IP y el puerto del cliente (IP, puerto)

    except OSError: # error que puede ocurrir si el socket ya esta cerrado o en un estado invalido al intentar obtner su nombre.
        nombre_cliente = "<desconocido>"
    with clientes_lock:
        if socket_cliente in sockets_clientes:
            sockets_clientes.remove(socket_cliente)
            print(f"Cliente {nombre_cliente} desconectado y removido de la lista. Clientes activos: {len(sockets_clientes)}")
        else:
            print(f"Intento de remover cliente {nombre_cliente} que ya no esta en la lista.")
    
    try:
        socket_cliente.shutdown(socket.SHUT_RDWR) # intenta apagar el socket para futuras lecturas y escrituras

    except OSError as e:  
        print(f"Error al intentar apagar el socket {nombre_cliente}: {e}")

    finally:
        socket_cliente.close()  # libera formalmente los recursos del sistema operativo asociados al sockect
        print(f"Socket {nombre_cliente} cerrado.")
        
if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\nPrograma principal terminado por (Ctrl+C).")
    except Exception as e:
        print(f"Ha ocurrido un error inesperado en el servidor principal: {e}")
    sys.exit(0)





              







