###########################################################################################################
#  Date            Author           Project compatibility            Changes
#  2026/09/07      Collier.Liu      new add script                   new add script
###########################################################################################################

print("QuecKaTester Script starts")
test_environment_ready = "Ready"

import psutil
from pywinauto.mouse import click

#######################################################################################
#   TEST SET UP:
#######################################################################################
# -------------------------------- Set up -------------------------------
try:
    print("\n---------------------------Test Case execution enviroment set up---------------------------")

    try:
        print("\nTest Environment Step 1: Read values from ini files:")
        Serial_BaudRate = get_ini_value(SERIAL_PORT_INI, 'Serial Port', 'Speed')
        Serial_Data = int(get_ini_value(SERIAL_PORT_INI, 'Serial Port', 'Data'))
        Serial_Stop = int(get_ini_value(SERIAL_PORT_INI, 'Serial Port', 'Stop'))
        Serial_Parity = get_ini_value(SERIAL_PORT_INI, 'Serial Port', 'Parity')

    except Exception as e:
        print(e)
        test_environment_ready = "Not_Ready"
        raise Exception("---->Problem: Exception happens when reading parameter from initial files !!!")


except Exception as ie:
    uploadTaskInfo(main_task_id, 'ERROR', repr(ie))
    print(ie)
    print("-------->Problem: Initialization Error !!!")
    test_environment_ready = "Not_Ready"

print("\n------------Test Environment check: End------------")

print("\n----- Test Body Start -----\n")
#######################################################################################
#   TEST BODY:
#######################################################################################
# -------------------------------- Test Body -------------------------------
test_id = 'UDS_test_01_006_001'
PRINT_START_FUNC(test_id)
VarGlobal.statOfItem = "OK"

APP_PATH = r'C:\Program Files\TOOMOSS\TCANLINPro\TCANLINPro.exe'
PROCESS_NAME = APP_PATH.split('\\')[-1]

# 目标端口名
TARGET_PORT_NAME = "CAN/ELINS/MeLiBu/LUMIBUS[1]"

# 同一行拆分为 3 列时：
# 0 = 名称列
# 1 = 启动列
# 2 = 停止列
START_COLUMN_INDEX_IN_ROW = 1

print("\n**********************************************************************************************\n")
print("%s: 进入扩展会话" % test_id)
print("\n**********************************************************************************************\n")


def kill_process_by_name(process_name):
    found = False
    for proc in psutil.process_iter(['pid', 'name']):
        try:
            proc_name = proc.info['name'] or ""
            if process_name.lower() in proc_name.lower():
                p = psutil.Process(proc.info['pid'])
                p.terminate()
                p.wait(timeout=3)
                found = True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        except psutil.TimeoutExpired:
            try:
                p.kill()
            except Exception:
                pass

    if found:
        time.sleep(1)


def start_app(app_path):
    process = subprocess.Popen([app_path], cwd=os.path.dirname(app_path))
    app = pywinauto.Application(backend='uia').connect(process=process.pid, timeout=20)

    main_window = app.window(title_re=".*TCANLIN.*")
    if not main_window.exists(timeout=20):
        raise RuntimeError("主窗口加载超时!")

    return app, main_window


def get_tree(main_window):
    tree_spec = main_window.child_window(
        auto_id="MainWindow.dock0.DialogDeviceManage.treeWidget",
        control_type="Tree"
    )
    tree_spec.wait("exists ready", timeout=15)
    return tree_spec.wrapper_object()


def get_same_row_items(tree, row_text):
    items = tree.descendants(control_type="TreeItem")

    target_top = None
    target_bottom = None

    for item in items:
        try:
            if item.window_text() == row_text:
                rect = item.rectangle()
                target_top = rect.top
                target_bottom = rect.bottom
                break
        except Exception:
            pass

    if target_top is None:
        raise RuntimeError(f"未找到目标端口: {row_text}")

    same_row_items = []
    for item in items:
        try:
            rect = item.rectangle()
            if rect.top == target_top and rect.bottom == target_bottom:
                same_row_items.append((item, rect))
        except Exception:
            pass

    same_row_items.sort(key=lambda x: x[1].left)
    return same_row_items


def click_row_column_center(row_items, column_index):
    if column_index < 0 or column_index >= len(row_items):
        raise RuntimeError(
            f"列索引越界: {column_index}, 当前这一行只有 {len(row_items)} 列"
        )

    _, rect = row_items[column_index]

    x = (rect.left + rect.right) // 2
    y = (rect.top + rect.bottom) // 2

    click(coords=(x, y))


def click_start_by_port_name(main_window, port_name, start_column_index=1):
    tree = get_tree(main_window)

    row_items = get_same_row_items(tree, port_name)
    click_row_column_center(row_items, start_column_index)


def get_outer_window(app, timeout=10):
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            handle = pywinauto.findwindows.find_windows(process=app.process)[0]
            outer_window = app.window(handle=handle)
            if outer_window.exists(): return outer_window
        except Exception:
            time.sleep(1)
    raise TimeoutError("CRITICAL ERROR: 无法获取弹出的子窗口/外部窗口!")


try:
    if test_environment_ready != "Ready":
        raise Exception("---->Problem: Test Environment Is Not Ready !!!")

    uploadTaskInfo(main_task_id, 'INFO', 'Test Step 1: 雷达上电开机')

    uploadTaskInfo(main_task_id, 'INFO', 'Test Step 2: 进入默认会话ID 0x750：data = 02 10 01 FF FF FF FF FF')
    kill_process_by_name(PROCESS_NAME)
    app, main_window = start_app(APP_PATH)

    time.sleep(1.5)

    click_start_by_port_name(
        main_window=main_window,
        port_name=TARGET_PORT_NAME,
        start_column_index=START_COLUMN_INDEX_IN_ROW
    )

    win_after_start = get_outer_window(app)
    # win_after_start.print_control_identifiers()
    win_after_start.child_window(title="OK", control_type="Button").wrapper_object().click_input()
    main_window.child_window(title="发送数据", control_type="Button").wrapper_object().click_input()
    after_click_send_data_win = get_outer_window(app)
    # after_click_send_data_win.print_control_identifiers()
    after_click_send_data_win.child_window(title="发送CAN数据", control_type="MenuItem").wrapper_object().click_input()
    after_send_can_data = get_outer_window(app)
    # after_send_can_data.print_control_identifiers()
    after_send_can_data.child_window(title="CAN UDS诊断", control_type="MenuItem").wrapper_object().click_input()
    after_uds = get_outer_window(app)
    # after_uds.print_control_identifiers()
    after_uds.child_window(
        auto_id="MainWindow.DialogCANUDS.tabWidget.qt_tabwidget_stackedwidget.FormCANUDS.splitterMain.splitter.layoutWidget.frame.lineEditRequestPDU",
        control_type="Edit").set_edit_text('10 03')
    after_uds.child_window(
        auto_id="MainWindow.DialogCANUDS.tabWidget.qt_tabwidget_stackedwidget.FormCANUDS.splitterMain.splitter.layoutWidget.frame.lineEditResponsePDU",
        control_type="Edit").set_edit_text('62')
    after_uds.child_window(title="立即发送",
                           auto_id="MainWindow.DialogCANUDS.tabWidget.qt_tabwidget_stackedwidget.FormCANUDS.splitterMain.splitter.layoutWidget.frame.pushButtonSend",
                           control_type="Button").click()
    time.sleep(2)
    # after_uds.print_control_identifiers()
    log_text = after_uds.child_window(
        auto_id="MainWindow.DialogCANUDS.tabWidget.qt_tabwidget_stackedwidget.FormCANUDS.splitterMain.splitter.frame_3.textBrowser",
        control_type="Text"
    ).window_text()
    print('#' * 30)
    print(f'log_text{log_text}')
    print('#' * 30)

    if '响应：RSID=50 DATA=03 00 32 13 88' in log_text:
        print('获取的响应符合预期，PASS')
    else:
        print('获取的响应符合预期，FAIL')
        VarGlobal.statOfItem = "NOK"
except Exception as te:
    uploadTaskInfo(main_task_id, 'ERROR', repr(te))
    VarGlobal.statOfItem = "NOK"
    print(te)
    print("------->Problem: exception raised during test case execution")

# Print test case execution result
print("\n**********************************************************************************************\n")
PRINT_TEST_RESULT(test_id, VarGlobal.statOfItem)

#######################################################################################
#   TEST CLEAN UP:
#######################################################################################
# -------------------------------- Clean Up -------------------------
print("\n***********************************************************************************************\n")
print("\n---------------------------Test Body End---------------------------")
uploadTaskInfo(main_task_id, 'INFO', 'Test Body End')
try:
    pass
except Exception as te:
    print(te)
    print("----Problem: Exception happened when restore the environment")
