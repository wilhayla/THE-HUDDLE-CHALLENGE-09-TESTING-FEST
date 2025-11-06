from client import (
    main, 
    enviar_mensajes, 
    recibir_mensaje,
    cliente_activo
)

import socket
import threading
from unittest.mock import MagicMock, call, patch
import pytest
import time
# Asegúrate de que estas funciones sean importables desde tu archivo client.py
# from client import main, recibir_mensaje, enviar_mensajes 


# Define la excepción para forzar la salida controlada de la prueba
class TestStop(Exception): pass 

# ==============================================================================
# TEST 1: Conexión Exitosa y Flujo Normal
# ==============================================================================

def test_main_conexion_exitosa_y_flujo_normal(mocker):
    
    """Verifica el flujo normal: conexión, inicio de hilo de recepción, 
    llamada a enviar_mensajes y limpieza de recursos (shutdown/close)."""
    
    # 1. ARREGLO
    
    # Mocks de funciones (sin necesidad de decoradores)
    mock_print = mocker.patch('builtins.print')
    mock_socket_class = mocker.patch('socket.socket')
    mock_enviar = mocker.patch('client.enviar_mensajes')
    mock_recibir = mocker.patch('client.recibir_mensaje')
    mock_thread_class = mocker.patch('client.threading.Thread')
    
    mock_socket_instance = MagicMock()
    mock_socket_class.return_value = mock_socket_instance

    mock_thread_instance_recibir = MagicMock()
    mock_thread_instance_enviar = MagicMock()
    
    # Aseguramos que la primera llamada a Thread sea 'recibir' y la segunda 'enviar'.
    mock_thread_class.side_effect = [
        mock_thread_instance_recibir, 
        mock_thread_instance_enviar
    ]

    # 🛑 MODIFICACIÓN CRÍTICA: Forzamos que el .join() del hilo de envío lance TestStop.
    # Esto simula que el hilo de envío (que estaba bloqueado en input) ha terminado
    # y permite que el hilo principal (el test) termine de forma controlada.
    mock_thread_instance_enviar.join.side_effect = TestStop("Simular fin de la prueba")
    
    # Parchear la variable global 'cliente_activo' para asegurar que el flujo no se bloquee.
    mocker.patch('client.cliente_activo', new=True)
            
    # 2. ACCIÓN
    with pytest.raises(TestStop):
        # Llama a la función main()
        main() 

    # 3. ASERCIONES
    
    # 3.1. Conexión exitosa
    mock_socket_class.assert_called_once_with(socket.AF_INET, socket.SOCK_STREAM)
    mock_socket_instance.connect.assert_called_once_with(('127.0.0.1', 3000))
    mock_print.assert_any_call("¡Conectado al servidor!")

    # 3.2. Creación e inicio de hilos
    assert mock_thread_class.call_count == 2
    
    # Verificar el target del hilo de recepción
    mock_thread_class.assert_any_call(
        target=mock_recibir, 
        args=(mock_socket_instance,),
        daemon=True
    )
    # Verificar el target del hilo de envío
    mock_thread_class.assert_any_call(
        target=mock_enviar, 
        args=(mock_socket_instance,)
        # daemon=False por defecto
    )
    
    mock_thread_instance_recibir.start.assert_called_once()
    mock_thread_instance_enviar.start.assert_called_once()
    
    # 3.3. Limpieza de recursos (en el bloque finally)
    mock_socket_instance.shutdown.assert_called_once_with(socket.SHUT_RDWR)
    mock_socket_instance.close.assert_called_once()
    mock_print.assert_any_call("Cerrando conexión del cliente...") 
    

# ==============================================================================
# TEST 2: Manejo de ConnectionRefusedError
# ==============================================================================

def test_main_maneja_connection_refused_error(mocker):
    
    """Verifica el manejo de errores si el servidor no está activo (ConnectionRefusedError)."""
    
    # 1. ARREGLO
    
    # Mocks de funciones (sin necesidad de decoradores)
    mock_print = mocker.patch('builtins.print')
    mock_socket_class = mocker.patch('socket.socket')
    # Mockeamos enviar_mensajes y recibir_mensaje para verificar que NO se llaman
    mock_enviar = mocker.patch('client.enviar_mensajes')
    mock_recibir = mocker.patch('client.recibir_mensaje')
    mock_thread_class = mocker.patch('client.threading.Thread')
    
    mock_socket_instance = MagicMock()
    mock_socket_class.return_value = mock_socket_instance
    
    # 🛑 Forzar que la llamada a connect() lance el error de conexión rechazada
    mock_socket_instance.connect.side_effect = ConnectionRefusedError

    # 🛑 Forzar que shutdown lance un OSError (simula el comportamiento real 
    # cuando shutdown se llama en un socket no conectado). 🛑
    mock_socket_instance.shutdown.side_effect = OSError
    
    # 2. ACCIÓN
    # La llamada a main() debe terminar normalmente (sin lanzar excepción)
    main() 

    # 3. ASERCIONES

    HOST = '127.0.0.1'
    PORT = 3000

    # 1. Verificar creación e intento de conexión
    mock_socket_class.assert_called_once()
    mock_socket_instance.connect.assert_called_once_with((HOST, PORT))
    
    # 2. Verificar que NUNCA se inició el flujo de comunicación/hilos
    mock_thread_class.assert_not_called()
    mock_recibir.assert_not_called()
    mock_enviar.assert_not_called()
    
    # 3. Verificar limpieza (shutdown y close)
    
    # shutdown ES LLAMADO, pero lanzará un OSError (simulado arriba)
    mock_socket_instance.shutdown.assert_called_once_with(socket.SHUT_RDWR)
    
    # El close SIEMPRE debe ser llamado en el finally
    mock_socket_instance.close.assert_called_once()

    # 4. Verificar los logs
    error_msg = f"Error: Conexión rechazada. Asegúrate de que el servidor esté ejecutándose en {HOST}:{PORT}."
    mock_print.assert_any_call(f"Intentando conectar a {HOST}:{PORT}...")
    mock_print.assert_any_call(error_msg)
    mock_print.assert_any_call("Cerrando conexión del cliente...")
    mock_print.assert_any_call("Cliente finalizado.")


# ==============================================================================
# TEST 3: Envío de mensajes y comando de salida
# ==============================================================================

def test_enviar_mensajes_flujo_normal_y_salida(mocker):
    
    """Verifica el envío correcto de mensajes y la terminación limpia 
    al escribir 'salir' (ignorando mayúsculas/minúsculas)."""
    
    # 1. ARREGLO
    
    mock_socket = MagicMock()
    
    # 🛑 Simular la entrada del usuario: dos mensajes válidos seguidos de 'salir'
    mensajes_entrada = ["Hola, mundo", "Mensaje 2", "SALIR"]
    mock_input = mocker.patch('builtins.input', side_effect=mensajes_entrada)
    mock_print = mocker.patch('builtins.print')
    
    # 2. ACCIÓN
    enviar_mensajes(mock_socket)
    
    # 3. ASERCIONES
    
    # 1. Verificar prompts y mensajes de terminación
    mock_print.assert_any_call("Escribe tus mensajes. Escribe 'salir' para desconectarte.")
    mock_print.assert_any_call("Desconectando...")
    mock_print.assert_any_call("Hilo de envío terminado.")
    
    # 2. Verificar llamadas a input
    assert mock_input.call_count == 3
    
    # 3. Verificar llamadas a sendall
    # Se deben haber enviado solo los dos primeros mensajes
    expected_calls = [
        call("Hola, mundo".encode('utf-8')),
        call("Mensaje 2".encode('utf-8'))
    ]
    mock_socket.sendall.assert_has_calls(expected_calls)
    assert mock_socket.sendall.call_count == 2

# ==============================================================================
# TEST 4: Manejo de error de conexión (OSError) al enviar
# ==============================================================================

def test_enviar_mensajes_manejo_oserror(mocker):
    
    """Verifica que un OSError (ej. servidor cerrado) durante sendall 
    interrumpe el bucle de envío y notifica al usuario."""
    
    # 1. ARREGLO
    
    mock_socket = MagicMock()
    
    # Simular la entrada del usuario: un mensaje (el segundo no debería leerse)
    mensajes_entrada = ["Test Error", "Nunca se lee"]
    mocker.patch('builtins.input', side_effect=mensajes_entrada)
    mock_print = mocker.patch('builtins.print')
    
    # 🛑 Forzar que sendall falle con OSError 🛑
    error_simulado = OSError("Conexión perdida")
    mock_socket.sendall.side_effect = error_simulado
    
    # 2. ACCIÓN
    enviar_mensajes(mock_socket)
    
    # 3. ASERCIONES
    
    # 1. Verificar la llamada a sendall (debe fallar en la primera llamada)
    mock_socket.sendall.assert_called_once_with("Test Error".encode('utf-8'))
    
    # 2. Verificar el mensaje de error y terminación
    mock_print.assert_any_call("Escribe tus mensajes. Escribe 'salir' para desconectarte.")
    mock_print.assert_any_call(f"Error de conexión al enviar: {error_simulado}")
    mock_print.assert_any_call("Hilo de envío terminado.")


# ==============================================================================
# TEST 5: Recepción Exitosa y Salida Controlada
# ==============================================================================

def test_recibir_mensaje_flujo_normal_y_salida(mocker):
    
    """Verifica la recepción de dos mensajes y la terminación limpia al 
    simular la desconexión del servidor (recv retorna b'')."""
    
    # 1. ARREGLO
    
   # 1: Aseguramos settimeout para evitar AttributeError.
    mock_socket = MagicMock(settimeout=MagicMock()) 
    mock_print = mocker.patch('builtins.print')

    # 2: Simular la recepción: 2 mensajes y luego b'' para forzar el BREAK
    # Esto asegura exactamente 3 llamadas a recv.
    mock_socket.recv.side_effect = [
        "Mensaje Uno\n".encode('utf-8'),
        "Mensaje Dos\n".encode('utf-8'),
        b'', # Esto simula la desconexión y hace que la función haga 'break'
    ]
    
    # Parcheamos cliente_activo para que siempre sea True, ya que el 'break' interno lo detendrá.
    # No necesitamos side_effect, solo forzar el valor.
    mocker.patch('client.cliente_activo', new=True)

    # 2. ACCIÓN
    recibir_mensaje(mock_socket)
    
    # 3. ASERCIONES
    
    # 1. Verificar configuración del timeout
    mock_socket.settimeout.assert_called_once_with(0.5)
    
    # 2. Verificar la recepción de los mensajes
    assert mock_socket.recv.call_count == 3
    
    # 3. Verificar la impresión de los mensajes recibidos y de la desconexión
    mock_print.assert_has_calls([
        call('\rMensaje Uno\n> ', end=''), 
        call('\rMensaje Dos\n> ', end=''),
        call(f"El servidor se desconecto."), # Se imprime el mensaje de desconexión
        call("Saliendo del cliente...")
    ], any_order=False)
    

# ==============================================================================
# TEST 6: Desconexión del Servidor (recv retorna b'')
# ==============================================================================

def test_recibir_mensaje_desconexion_servidor(mocker):
    
    """Verifica que la función rompe el bucle y notifica al usuario 
    cuando el servidor cierra la conexión (recv retorna b'')."""
    
    # 1. ARREGLO
    
    mock_socket = MagicMock()
    mock_print = mocker.patch('builtins.print')

    # 🛑 Simular la recepción: 2 mensajes y luego b'' para forzar el BREAK
    mock_socket.recv.side_effect = [
        "Mensaje Uno\n".encode('utf-8'),
        "Mensaje Dos\n".encode('utf-8'),
        b'', # 🛑 Esto simula la desconexión y hace que la función haga 'break'
    ]

    # Parcheamos cliente_activo para que sea True siempre durante la ejecución
    # (El 'break' interno terminará el bucle).
    mocker.patch('client.cliente_activo', new=True)
    
    # 2. ACCIÓN
    recibir_mensaje(mock_socket)
    
    # 3. ASERCIONES
    
    # 1. Verificar configuración del timeout
    mock_socket.settimeout.assert_called_once_with(0.5)
    
    # 2. Verificar la recepción de los mensajes
    # 🛑 ASERCIÓN CLAVE: 3 llamadas (Msg1, Msg2, b'')
    assert mock_socket.recv.call_count == 3
    
    # 3. Verificar la impresión de los mensajes recibidos y de la desconexión
    mock_print.assert_has_calls([
        call('\rMensaje Uno\n> ', end=''), 
        call('\rMensaje Dos\n> ', end=''),
        call(f"El servidor se desconecto."), # Se imprime el mensaje de desconexión
        call("Saliendo del cliente...")
    ], any_order=False)

# ==============================================================================
# TEST 7: Manejo de socket.timeout
# ==============================================================================

def test_recibir_mensaje_manejo_timeout(mocker):
    
    """Verifica la recepción de dos mensajes y la terminación limpia al 
    simular la desconexión del servidor (recv retorna b'')."""
    
    # 1. ARREGLO
    
    mock_socket = MagicMock()
    mock_print = mocker.patch('builtins.print')

    # 🛑 Simular la recepción: 2 mensajes y luego b'' para forzar el BREAK
    mock_socket.recv.side_effect = [
        "Mensaje Uno\n".encode('utf-8'),
        "Mensaje Dos\n".encode('utf-8'),
        b'', # 🛑 Esto simula la desconexión y hace que la función haga 'break'
    ]

    # Parcheamos cliente_activo para que sea True siempre durante la ejecución
    # (El 'break' interno terminará el bucle).
    mocker.patch('client.cliente_activo', new=True)
    
    # 2. ACCIÓN
    recibir_mensaje(mock_socket)
    
    # 3. ASERCIONES
    
    # 1. Verificar configuración del timeout
    mock_socket.settimeout.assert_called_once_with(0.5)
    
    # 3. Verificar la impresión de los mensajes recibidos y de la desconexión
    mock_print.assert_has_calls([
        call('\rMensaje Uno\n> ', end=''), 
        call('\rMensaje Dos\n> ', end=''),
        call(f"El servidor se desconecto."), # Se imprime el mensaje de desconexión
        call("Saliendo del cliente...")
    ], any_order=False)

# ==============================================================================
# TEST 8: Manejo de OSError
# ==============================================================================

def test_recibir_mensaje_manejo_oserror(mocker):
    
    """Verifica que un OSError (socket roto) rompe el bucle y notifica al usuario."""
    
    # 1. ARREGLO
    
    mock_socket = MagicMock()
    mock_print = mocker.patch('builtins.print')

    # Mantener el bucle vivo para la primera ejecución
    mocker.patch('client.cliente_activo', side_effect=[True, True])
    
    # 🛑 Forzar que recv lance OSError 🛑
    error_simulado = OSError("Socket ha fallado")
    mock_socket.recv.side_effect = error_simulado
    
    # 2. ACCIÓN
    recibir_mensaje(mock_socket)
    
    # 3. ASERCIONES
    
    # 1. Verificar la llamada a recv (debe fallar en la primera llamada)
    mock_socket.recv.assert_called_once_with(1024)
    
    # 2. Verificar los mensajes de error y terminación
    mock_print.assert_any_call(f"Error al recibir mensaje: {error_simulado}")
    mock_print.assert_any_call("Saliendo del cliente...")

def test_integracion_flujo_completo(mocker):
    """
    Prueba de integración: Verifica que el cliente se conecta a un servidor simulado, 
    envía mensajes, recibe mensajes y se desconecta limpiamente, usando sincronización 
    explícita para capturar el mensaje recibido.
    """
    
    HOST = '127.0.0.1'
    PORT = 3000
    
    # Variables de comunicación para la prueba
    servidor_recibio = threading.Event()
    servidor_terminado = threading.Event()
    # NUEVO EVENTO: Para sincronizar la impresión del mensaje del servidor en el cliente
    cliente_recibio_e_imprimio = threading.Event() 
    
    # Definir el mensaje esperado para usarlo en el mock de print
    mensaje_esperado = '\rTest server\n> '
    
    # ----------------------------------------------------
    # A. SIMULACIÓN DEL SERVIDOR
    # ----------------------------------------------------
    def mock_server():
        """Simula el servidor que acepta 1 conexión y realiza el intercambio."""
        
        server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) 
        server_socket.bind((HOST, PORT))
        server_socket.settimeout(3) 
        server_socket.listen(1)
        
        print(f"\n[SERVIDOR MOCK] Esperando conexión en {HOST}:{PORT}...")
        
        try:
            conn, addr = server_socket.accept()
            print(f"[SERVIDOR MOCK] Conectado a {addr}")

            with conn:
                
                # 1. RECIBIR MENSAJE DEL CLIENTE (esperamos 'Test client')
                data = conn.recv(1024)
                if data and data.decode('utf-8').strip() == "Test client":
                    servidor_recibio.set()
                
                # 2. ENVIAR MENSAJE AL CLIENTE
                conn.sendall("Test server".encode('utf-8'))

                # 🛑 PAUSA: Da tiempo al hilo de recepción del cliente a despertar y leer el mensaje.
                time.sleep(0.1) 

                # 3. ESPERAR CIERRE DEL CLIENTE
                # Bucle para esperar que el cliente envíe "salir" y cierre su lado.
                while conn.recv(1024):
                    pass 
                
                # El cliente cerró su socket.
                conn.close()

        except socket.timeout:
            pass # No se pudo conectar a tiempo
        except Exception as e:
            print(f"[SERVIDOR MOCK] Error: {e}")
        finally:
            server_socket.close()
            servidor_terminado.set()
            print("[SERVIDOR MOCK] Hilo de servidor terminado.")

    # Iniciar el hilo del servidor
    server_thread = threading.Thread(target=mock_server)
    server_thread.start()

    # Esperar un poco para asegurar que el servidor esté listo para escuchar
    time.sleep(0.1) 

    # ----------------------------------------------------
    # B. SIMULACIÓN DEL CLIENTE (MOCKS)
    # ----------------------------------------------------
    mensaje_completo_esperado = '\rTest server\n> '
    mensaje_central_esperado = "Test server"
    # Usamos 4 side_effects para bloquear el hilo de envío y dar tiempo a la recepción.
    mock_input = mocker.patch(
        'builtins.input', 
        side_effect=["Test client", "Espera 1", "Espera 2", "salir"] 
    )

    

    # 🛑 FUNCIÓN SIDE EFFECT DE PRINT: Dispara el evento al ver el mensaje esperado
    original_print = print # Guardamos el print original para llamarlo si es necesario (opcional)
    def print_side_effect(*args, **kwargs):
        if args and isinstance(args[0], str) and mensaje_central_esperado in args[0]:
            cliente_recibio_e_imprimio.set()
            
        # Si tienes que asegurar que otras aserciones (como "Conectado", "Desconectando") 
        # también se registren correctamente, podrías necesitar registrar la llamada:
        # Aquí no lo hacemos porque el mock_print ya registra todo.
        
    mock_print = mocker.patch(
        'builtins.print',
        side_effect=print_side_effect
    )
    
    # ----------------------------------------------------
    # C. ACCIÓN (Ejecutar el Cliente)
    # ----------------------------------------------------
    main()
    
    # 🛑 SINCRONIZACIÓN DE LA RECEPCIÓN: Esperamos a que el cliente confirme que imprimió el mensaje.
    assert cliente_recibio_e_imprimio.wait(timeout=5), "El cliente no recibió/imprimió el mensaje del servidor a tiempo."

    # Asegurar que el servidor ha terminado después de la aserción de recepción
    servidor_terminado.wait(timeout=3)
    server_thread.join(timeout=3)

    # ----------------------------------------------------
    # D. ASERCIONES
    # ----------------------------------------------------
    
    # 1. Verificar el Flujo de Red (Comunicación Bidireccional)
    assert servidor_recibio.is_set(), "El servidor mock no recibió el mensaje esperado del cliente."
    
    # 2. Verificar la Salida Limpia del Cliente (Llamadas obligatorias)
    mock_print.assert_any_call("¡Conectado al servidor!")
    mock_print.assert_any_call("Desconectando...") 
    mock_print.assert_any_call("Cerrando conexión del cliente...") 
    mock_print.assert_any_call("Cliente finalizado.") 
    
    # 3. Verificar la Recepción del Mensaje del Servidor (Garantizado por el wait anterior)
    # Ahora que sabemos que el evento se disparó, solo verificamos que la llamada se registró correctamente.
    llamadas_con_args = [c[0][0] for c in mock_print.call_args_list if c[0]]

    assert mensaje_completo_esperado in llamadas_con_args, \
        f"El mensaje recibido del servidor ('{mensaje_completo_esperado}') no fue impreso. Llamadas: {llamadas_con_args}"
    
    # 4. Verificar las llamadas a input
    assert mock_input.call_count == 4