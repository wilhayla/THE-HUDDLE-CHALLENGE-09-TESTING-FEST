# test_server.py
from unittest import mock
import pytest
from unittest.mock import MagicMock, patch
import socket
import threading
import time
import sys

# Importamos las funciones y variables globales del archivo server.py
# (Asegúrate de que este archivo de prueba esté en una ubicación donde pueda importar server.py)
from server import (
    remover_cliente, 
    Broadcast_mensajes, 
    manejo_de_cliente,
    sockets_clientes, 
    clientes_lock,
    main,
    SalidaTest
)


def test_configuracion_y_arranque_del_servidor(mocker):
    """
    Verifica que el servidor configure el host, puerto, 
    y llame a bind() y listen() con lo argumentos correctos.
    """

    # --- 1. ARREGLO (MOCKING DE DEPENDENCIAS) ---

    # a. Mockear la instancia del socket (que contendra bind, listen, accept, etc)
    mock_socket_instance = MagicMock()

    # b. Reemplazar la creacion del socket real (socket.socket) con nuestro mock
    # El path de mockeo debe ser 'server.socket.socket'

    mock_socket_class = mocker.patch('server.socket.socket', return_value=mock_socket_instance)

    # c. Detener el bucle infinito: Hacemos que .accept() lance la excepción SalidaTest
    # Esto asegura que el test ejecute la configuración inicial y luego salga.
    mock_socket_instance.accept.side_effect = SalidaTest

    # d. Mockear las dependencias globales para evitar errores:
    # Estas variables globales deben existir para que 'main()' se ejecute.
    mocker.patch('server.clientes_lock')
    mocker.patch('server.sockets_clientes')

    # Mockear el manejo de clientes para evitar problemas de threading
    mocker.patch('server.manejo_de_cliente')
    mocker.patch('server.remover_cliente')
    mocker.patch('server.threading.Thread')

    # --- 2. ACCION (EJECUCION)
    try:
        main()
    except SalidaTest:
        # Capturamos la excepción para detener el test sin fallar
        pass

    # --- 3. ASERCIONES (VERIFICACIÓN) ---

    # 1. Verificar que el socket se creó con la configuración TCP/IPv4.
    # El socket real de la librería se usó para la creación.
    mock_socket_class.assert_called_once_with(
        socket.AF_INET,
        socket.SOCK_STREAM
    )

    # 2. Verificar que se llamó a .bind() con la dirección IP y el puerto correctos.
    mock_socket_instance.bind.assert_called_once_with(('127.0.0.1', 3000))

    # 3. Verificar que se llamó a .listen() con la longitud de cola esperada (5).
    mock_socket_instance.listen.assert_called_once_with(5)

    # 4. Verificar que se estableció el timeout
    mock_socket_instance.settimeout.assert_called_once_with(1.0)

def test_manejo_de_cliente_recibe_y_difunde(mocker):
    """
    Verifica que manejo_de_cliente:
    1. Reciba un mensaje correctamente.
    2. Formatee y llame a Broadcast_mensajes con el formato correcto.
    3. Finalice la ejecución al recibir una señal de desconexión (datos vacíos).
    4. Llame a remover_cliente al finalizar.
    """
    
    # --- 1. ARREGLO ---
    
    # a. Definir datos de prueba
    TEST_DIRECCION = ('192.168.1.100', 55000)
    TEST_MENSAJE_BRUTO = b"Hola mundo"
    TEST_MENSAJE_ESPERADO = f"[{TEST_DIRECCION[0]}:{TEST_DIRECCION[1]}] Hola mundo\n".encode('utf-8')

    # b. Mockear la función de difusión y la de limpieza
    mock_broadcast = mocker.patch('server.Broadcast_mensajes')
    mock_remover_cliente = mocker.patch('server.remover_cliente')

    # c. Mockear el objeto socket (conex)
    mock_conex = MagicMock()

    # Configurar el side_effect para simular el ciclo de vida de la conexión:
    # 1. Recibir el mensaje de prueba.
    # 2. Recibir una cadena vacía (b'') para simular la desconexión.
    mock_conex.recv.side_effect = [
        TEST_MENSAJE_BRUTO,
        b'', #El bucle debe romperse aqui (if not datos: break)
    ]

    # --- 2. ACCIÓN ---
    # Ejecutamos la función con los mocks
    manejo_de_cliente(mock_conex, TEST_DIRECCION)

    # --- 3. ASERCIONES ---
    
    # 1. Se verifica que se intento recibir datos con el tamano de buffer (1024) y
    # que el bucle de recepcion itero 2 veces, la primera para recibir el mensaje,
    # la segunda para recibir un mensaje vacio y desconectarse.
    mock_conex.recv.assert_any_call(1024)
    assert mock_conex.recv.call_count == 2

    # 2. Verificar que se llamó a Broadcast_mensajes una vez con el mensaje formateado correctamente.
    mock_broadcast.assert_called_once_with(
        TEST_MENSAJE_ESPERADO,
        mock_conex
    )

    # 3. Verificar que se llamó a la función de limpieza al finalizar.
    mock_remover_cliente.assert_called_once_with(mock_conex)

def test_manejo_de_cliente_ignora_mensaje_vacio_o_solo_espacios(mocker):
    """
    Verifica que manejo_de_cliente NO llame a Broadcast_mensajes
    cuando recibe un mensaje que está vacío o solo contiene espacios.

    """

    # --- 1. ARREGLO ---
    
    # Simular un mensaje vacío después de strip()
    TEST_MENSAGE_VACIO = b"    \n" # Datos con espacios y saltos de línea
    TEST_DIRECCION = ('192.168.1.101', 55001)

    mock_broadcast = mocker.patch('server.Broadcast_mensajes')
    mock_remover_cliente = mocker.patch('server.remover_cliente')

    mock_conex = MagicMock()
    # Configurar side_effect: Mensaje vacío, luego desconexión (b'') para terminar el bucle
    mock_conex.recv.side_effect = [
        TEST_MENSAGE_VACIO,
        b'',
    ]

    # --- 2. ACCIÓN ---
    manejo_de_cliente(mock_conex, TEST_DIRECCION)

    # --- 3. ASERCIONES (La clave para el Red-State) ---

    # 1. Verificar que Broadcast_mensajes NUNCA fue llamado. 👈 ESTO DEBE FALLAR AHORA
    mock_broadcast.assert_not_called()

    # 2. Verificar que remover_cliente fue llamado al salir del bucle.
    mock_remover_cliente.assert_called_once_with(mock_conex)


def test_broadcast_excluye_remitente_y_envia_a_todos(mocker):
    """
    Verifica que Broadcast_mensajes:
    1. Envíe el mensaje a todos los sockets en la lista global.
    2. Excluya el socket del remitente (socket_envio).
    """
    
    # --- 1. ARREGLO ---
    
    # a. Definir el mensaje y crear los sockets mockeados
    TEST_MENSAJE = b"Hola a todos"
    mock_remitente = MagicMock()
    mock_cliente_a = MagicMock()
    mock_cliente_b = MagicMock() # Un tercer cliente para asegurar la difusión

    # b. Mockear la lista global sockets_clientes y la llave
    mock_clientes_lock = mocker.patch('server.clientes_lock')
    mock_sockets_clientes = mocker.patch('server.sockets_clientes',
                                        new=[mock_remitente, mock_cliente_a, mock_cliente_b])

    # c. Mockear la función de limpieza (remover_cliente) para evitar errores
    mocker.patch('server.remover_cliente')

    # d. Configurar getpeername() en mocks para evitar fallos en los logs de error (aunque es opcional)
    # mock_cliente_a.getpeername.return_value = ('1.1.1.1', 1000)
    # mock_cliente_b.getpeername.return_value = ('2.2.2.2', 2000)

    # --- 2. ACCIÓN ---
    # Llamar a la función, usando mock_remitente como socket_envio
    Broadcast_mensajes(TEST_MENSAJE, mock_remitente)

    # --- 3. ASERCIONES ---
    
    # 1. Verificar que el Remitente NO recibió el mensaje.
    mock_remitente.send.assert_not_called()
    
    # 2. Verificar que los Clientes A y B SÍ recibieron el mensaje.
    mock_cliente_a.send.assert_called_once_with(TEST_MENSAJE)
    mock_cliente_b.send.assert_called_once_with(TEST_MENSAJE)


def test_broadcast_maneja_broken_pipe_y_remueve_cliente(mocker):
    """
    Verifica que si ocurre un BrokenPipeError:
    1. Se llama a remover_cliente para limpiar el socket.
    2. Se llama a getpeername() para el log de error antes de la remoción.
    """
    
    # --- 1. ARREGLO ---
    
    TEST_MENSAJE = b"Mensaje fallido"
    mock_remitente = MagicMock()
    mock_cliente_fallido = MagicMock()
    
    # Hacemos que la llamada a .send() de mock_cliente_fallido lance un BrokenPipeError.
    mock_cliente_fallido.send.side_effect = BrokenPipeError("El cliente se fue")
    
    # Aseguramos que getpeername() devuelva algo para el log de error
    mock_cliente_fallido.getpeername.return_value = ('9.9.9.9', 9999) 
    
    # Mockear las dependencias
    mocker.patch('server.clientes_lock')
    mocker.patch('server.sockets_clientes', 
                 new=[mock_remitente, mock_cliente_fallido])
    mock_remover_cliente = mocker.patch('server.remover_cliente')

    # --- 2. ACCIÓN ---
    Broadcast_mensajes(TEST_MENSAJE, mock_remitente)
    
    # --- 3. ASERCIONES (Verificación de la Lógica de Error) ---
    
    # 1. Verificar que se intentó enviar el mensaje.
    mock_cliente_fallido.send.assert_called_once_with(TEST_MENSAJE)
    
    # 2. Verificar que se llamó a la función de limpieza. (✅ Requerimiento TDD implícito)
    mock_remover_cliente.assert_called_once_with(mock_cliente_fallido)
    
    # 3. Verificar que se intentó obtener el nombre del cliente para el log de error.
    mock_cliente_fallido.getpeername.assert_called_once()


def test_remover_cliente_limpia_recursos_y_lista(mocker):
    """
    Verifica que la función remover_cliente:
    1. Cierre el socket (close).
    2. Remueva el socket de la lista global sockets_clientes.
    3. Use el lock para proteger la lista.
    """
    # --- 1. ARREGLO ---
    
    mock_socket_a = MagicMock() # El socket a remover
    mock_socket_b = MagicMock() # Un socket que debe permanecer
    
    # 1. Configurar getpeername() para el log de éxito
    TEST_NOMBRE = ('10.0.0.1', 45000)
    mock_socket_a.getpeername.return_value = TEST_NOMBRE 
    
    # 2. Mockear el estado global (lista y lock).
    # Usamos 'new' para que la lista mockeada sea mutable y refleje la remoción.
    mock_sockets_clientes = mocker.patch('server.sockets_clientes', 
                                         new=[mock_socket_a, mock_socket_b])
    
    # Crear un MagicMock que simule un lock
    mock_lock_instance = MagicMock()

    # Parchear el lock global con nuestra instancia mockeada
    mocker.patch('server.clientes_lock', new=mock_lock_instance)
    
    mocker.patch.object(mock_lock_instance, '__enter__', return_value=None)
    mocker.patch.object(mock_lock_instance, '__exit__', return_value=None)

    # --- 2. ACCIÓN ---
    remover_cliente(mock_socket_a)
    
    # --- 3. ASERCIONES ---
    
    # 1. Verificar que el socket fue cerrado formalmente (finally).
    mock_socket_a.close.assert_called_once()
    
    # 2. Verificar que se intentó apagar el socket (shutdown).
    mock_socket_a.shutdown.assert_called_once_with(socket.SHUT_RDWR)
    
    # 3. Verificar que se usó el Lock para proteger la lista.
    mock_lock_instance.__enter__.assert_called_once()
    mock_lock_instance.__exit__.assert_called_once()
    
    # 4. Verificar el estado final de la lista.
    assert mock_socket_a not in mock_sockets_clientes, "El socket a remover debe haber sido eliminado de la lista global."
    assert mock_socket_b in mock_sockets_clientes, "Los sockets activos deben permanecer."


def test_remover_cliente_maneja_error_getpeerme(mocker):
    """
    Verifica que si getpeername() falla (OSError), el cliente se marque como
    <desconocido> pero que AÚN ASÍ sea cerrado y removido de la lista.
    """
    # --- 1. ARREGLO ---
    # simula el socket que sera removido
    mock_socket_desconocido = MagicMock()
    
    """Se configura el .getpeername() para que lance un OSError
    simulando un fallo cuando el codigo intenta leer la direccion 
    del cliente.
    """
    mock_socket_desconocido.getpeername.side_effect = OSError("Socket inválido")
    
    # Mockear el estado global (lista)
    # la lista inicializa con el unico socket que sera removido (mock_socket_desconocido)
    mock_sockets_clientes = mocker.patch('server.sockets_clientes', 
                                         new=[mock_socket_desconocido])
    
    # Mockear el Lock de forma robusta (¡LA CLAVE!)
    mock_lock_global = MagicMock()
   
    mocker.patch('server.clientes_lock', new=mock_lock_global) # Parchear la global

    mock_lock_global.__enter__.return_value = mock_lock_global
    mock_lock_global.__exit__.return_value = None
    
    mock_print = mocker.patch('builtins.print')

    # --- 2. ACCIÓN ---
    remover_cliente(mock_socket_desconocido)
    
    # --- 3. ASERCIONES ---
    
    # 1. Verificar el Lock
    mock_lock_global.__enter__.assert_called_once()
    mock_lock_global.__exit__.assert_called_once()
    
    # 2. El socket debe ser cerrado, independientemente del error inicial.
    mock_socket_desconocido.close.assert_called_once()
    
    # 3. El socket debe ser removido de la lista.
    assert mock_socket_desconocido not in mock_sockets_clientes
    
    # 4. Verificar que se usó el nombre <desconocido> en la impresión de log.
    mock_print.assert_any_call(
        'Cliente <desconocido> desconectado y removido de la lista. Clientes activos: 0'
    )

# PRUEBA DE INTEGRACION

"""
El objetivo es validar el comportamiento de todo el sistema funcionando
en conjunto, incluyendo los sockets y el threading real.

Este prueba simulara el flujo de comunicacion de extremo a extremo.

Este test se conectara al servidor de forma real.
"""

HOST = '127.0.0.1'
PORT = 3000
SERVER_ADDRESS = (HOST, PORT)

def test_integracion_broadcast_entre_multiples_clientes():
        
        """
        Verifica que el servidor, cuando se ejecuta en un hilo separado,
        maneje la conexion de dos clientes y difunda mensajes entre ellos.
        """

        # --- ARREGLO (Setup del Servidor y Clientes Reales) ---
    
        # 1. Ejecutar el servidor en un hilo separado
        server_thread = threading.Thread(target=main, daemon=True)
        server_thread.start()
        time.sleep(0.1) # Esperar a que el servidor se inicialize

        # 2. Crear y conectar clientes reales.
        try:
            # Cliente 1 (remitente)
            client1 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client1.connect(SERVER_ADDRESS)

            # Cliente 2 (receptor)
            client2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client2.connect(SERVER_ADDRESS)

            time.sleep(0.1) # Dar tiempo al servidor para crear hilos de manejo

            # Datos de prueba
            TEST_MESSAGE = "Testing Integration"

            # ---ACCION (Cliente 1 envia) ---
            client1.sendall(TEST_MESSAGE.encode('utf-8'))
            time.sleep(0.1) # Dar tiempo al servidor para procesar y difundir

            # --- ASERCIONES (Cliente 2 recibe) ---
            # Cliente 2 intenta recibir datos

            received_data_c2 = client2.recv(1024).decode('utf-8').strip()

            # El mensaje esperado debe incluir el formato [IP:Puerto]
            # (Nota: Obtenemos la IP de client1 para el formato)
            client1_ip, client1_port = client1.getsockname()
            expected_prefix = f"[{client1_ip}:{client1_port}]"

            # 1. Verificar que el cliente 2 recibio el mensaje
            assert TEST_MESSAGE in received_data_c2, \
                    f"El receptor no recibio el mensaje esperado. Recibido: {received_data_c2}"
              
            # 2. Verificar que el mensaje tiene el formato correcto (IP y Puerto)
            assert received_data_c2.startswith(expected_prefix), \
                    f"El mensaje recibido no tiene el formato correcto. Recibido: {received_data_c2}"
              
            # 3. Verificar que Cliente 1 (Remitente) NO recibió el mensaje (si la lógica es no auto-difundir)
            # Hacemos una lectura no bloqueante para confirmar que no hay datos pendientes
            client1.settimeout(0.1)
            try:
                client1.recv(1024)
                assert False, "El remitente recibio su propio mensaje, lo cual es inesperado."
            except socket.timeout:
                # Esto es lo esperado: el remitente no debe recibir el mensaje
                assert True
        finally:
            # --- CLEANUP (Cierre de recursos) ---
            client1.close()
            client2.close()

            # Nota: El servidor terminará automáticamente porque su hilo es 'daemon=True'

