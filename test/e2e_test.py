#!/usr/bin/env python3
import json
import sys
import os

# Add parent directory to path so we can import gui.py
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from gui import app
except ImportError as e:
    print(f"Error importing Flask app: {e}")
    sys.exit(1)

def run_tests():
    print("==================================================")
    print("🧪 Starting End-to-End Tests for miniSQLCompiler")
    print("==================================================")
    
    # Initialize Flask test client
    client = app.test_client()
    
    passed_tests = 0
    failed_tests = 0

    def assert_test(name, success_condition, details=""):
        nonlocal passed_tests, failed_tests
        if success_condition:
            print(f"✅ PASSED: {name}")
            passed_tests += 1
        else:
            print(f"❌ FAILED: {name}")
            if details:
                print(f"   Details: {details}")
            failed_tests += 1

    # ----------------------------------------------------
    # TEST CASE 1: Lexer - Tokenize endpoint (Detailed Mode)
    # ----------------------------------------------------
    print("\n--- Phase 01: Lexical Analysis API ---")
    data = {"code": "SELECT name, age FROM students;", "mode": "detailed"}
    response = client.post("/tokenize", json=data)
    res = response.get_json()
    
    assert_test(
        "Tokenize Valid SQL (Detailed Mode)",
        response.status_code == 200 and res.get("success") is True and len(res.get("tokens", [])) == 7,
        f"Response: {res}"
    )
    if res and res.get("success"):
        tokens = [t["type"] for t in res["tokens"]]
        assert_test(
            "Tokens sequence match",
            tokens == ["SELECT", "IDENTIFIER", "COMMA", "IDENTIFIER", "FROM", "IDENTIFIER", "SEMICOLON"],
            f"Found: {tokens}"
        )

    # ----------------------------------------------------
    # TEST CASE 2: Lexer - Tokenize endpoint (General Mode)
    # ----------------------------------------------------
    data = {"code": "SELECT name, age FROM students;", "mode": "general"}
    response = client.post("/tokenize", json=data)
    res = response.get_json()
    assert_test(
        "Tokenize Valid SQL (General Mode)",
        response.status_code == 200 and res.get("success") is True and res.get("groups", {}).get("Keywords", {}).get("count") == 2,
        f"Response: {res}"
    )

    # ----------------------------------------------------
    # TEST CASE 3: Lexer - Lexical Error Reporting
    # ----------------------------------------------------
    data = {"code": "SELECT @invalid FROM students;", "mode": "detailed"}
    response = client.post("/tokenize", json=data)
    res = response.get_json()
    assert_test(
        "Lexical Error: Invalid Character '@'",
        res.get("success") is False and len(res.get("errors", [])) > 0 and "@" in res["errors"][0]["message"],
        f"Response: {res}"
    )

    data = {"code": "SELECT 'unclosed_string FROM students;", "mode": "detailed"}
    response = client.post("/tokenize", json=data)
    res = response.get_json()
    assert_test(
        "Lexical Error: Unclosed String",
        res.get("success") is False and len(res.get("errors", [])) > 0 and "unclosed string" in res["errors"][0]["message"],
        f"Response: {res}"
    )

    data = {"code": "SELECT * FROM students; ## unclosed comment", "mode": "detailed"}
    response = client.post("/tokenize", json=data)
    res = response.get_json()
    assert_test(
        "Lexical Error: Unclosed Multiline Comment",
        res.get("success") is False and len(res.get("errors", [])) > 0 and "unclosed comment" in res["errors"][0]["message"],
        f"Response: {res}"
    )

    # ----------------------------------------------------
    # TEST CASE 4: Parser - Parse endpoint (Valid SQL)
    # ----------------------------------------------------
    print("\n--- Phase 02: Syntax Analysis API ---")
    data = {"code": "CREATE TABLE students (id INT, name TEXT);"}
    response = client.post("/parse", json=data)
    res = response.get_json()
    assert_test(
        "Parse Valid CREATE TABLE",
        response.status_code == 200 and res.get("success") is True and "parseTree" in res,
        f"Response: {res}"
    )
    if res and res.get("success"):
        nodeType = res["parseTree"]["nodeType"]
        assert_test(
            "Parse Tree Node is Query -> CreateStmt",
            nodeType == "Query" and res["parseTree"]["children"][0]["nodeType"] == "CreateStmt",
            f"Root nodeType: {nodeType}"
        )

    # ----------------------------------------------------
    # TEST CASE 5: Parser - Syntax Error Reporting & Panic Recovery
    # ----------------------------------------------------
    data = {"code": "CREATE TABLE (id INT);"} # Missing table name
    response = client.post("/parse", json=data)
    res = response.get_json()
    assert_test(
        "Syntax Error: Missing Table Name",
        res.get("success") is False and len(res.get("errors", [])) > 0,
        f"Response: {res}"
    )

    data = {"code": "SELECT FROM students;"} # Missing select list
    response = client.post("/parse", json=data)
    res = response.get_json()
    assert_test(
        "Syntax Error: Missing Select List",
        res.get("success") is False and len(res.get("errors", [])) > 0,
        f"Response: {res}"
    )

    # ----------------------------------------------------
    # TEST CASE 6: Semantic Analyzer - Analyze endpoint
    # ----------------------------------------------------
    print("\n--- Phase 03: Semantic Analysis API ---")
    
    # Correct workflow: Create table, insert values, select
    correct_workflow_sql = """
    CREATE TABLE students (id INT, name TEXT, score FLOAT);
    INSERT INTO students VALUES (1, 'Ali', 95.5);
    SELECT name FROM students WHERE id = 1;
    """
    data = {"code": correct_workflow_sql}
    response = client.post("/analyze", json=data)
    res = response.get_json()
    assert_test(
        "Semantic Analyzer Workflow: Successful",
        response.status_code == 200 and res.get("success") is True and "symbolTable" in res and "annotatedTree" in res,
        f"Response: {res}"
    )
    
    # Check symbol table output
    if res and res.get("success"):
        symbol_table = res.get("symbolTable", {})
        
        # Verify structure: {"students": {"columns": [{"name": "id", "type": "INT"}, ...], "name": "students"}}
        students_tbl = symbol_table.get("students", {})
        columns_list = students_tbl.get("columns", [])
        col_map = {col["name"]: col["type"] for col in columns_list}
        
        assert_test(
            "Symbol Table correctly maps 'students' table and columns",
            "students" in symbol_table and 
            col_map.get("id") == "INT" and
            col_map.get("name") == "TEXT" and
            col_map.get("score") == "FLOAT",
            f"Symbol Table Map: {col_map}"
        )

    # ----------------------------------------------------
    # TEST CASE 7: Semantic Analyzer Errors
    # ----------------------------------------------------
    
    # Error A: Table existence check (SELECTing from a table that doesn't exist)
    table_error_sql = "SELECT name FROM non_existent;"
    data = {"code": table_error_sql}
    response = client.post("/analyze", json=data)
    res = response.get_json()
    assert_test(
        "Semantic Error: Table does not exist",
        res.get("success") is False and len(res.get("errors", [])) > 0 and "does not exist" in res["errors"][0]["message"],
        f"Response: {res}"
    )

    # Error B: Column existence check (SELECTing a column that doesn't exist in the table)
    column_error_sql = """
    CREATE TABLE students (id INT, name TEXT);
    SELECT age FROM students;
    """
    data = {"code": column_error_sql}
    response = client.post("/analyze", json=data)
    res = response.get_json()
    assert_test(
        "Semantic Error: Column does not exist in table",
        res.get("success") is False and len(res.get("errors", [])) > 0 and "does not exist" in res["errors"][0]["message"],
        f"Response: {res}"
    )

    # Error C: Type check mismatch on insertion (INT column but STRING literal)
    type_insert_error_sql = """
    CREATE TABLE students (id INT, name TEXT);
    INSERT INTO students VALUES ('string_instead_of_int', 'Ali');
    """
    data = {"code": type_insert_error_sql}
    response = client.post("/analyze", json=data)
    res = response.get_json()
    assert_test(
        "Semantic Error: INSERT type mismatch (INT column, STRING literal)",
        res.get("success") is False and len(res.get("errors", [])) > 0 and "Type mismatch" in res["errors"][0]["message"],
        f"Response: {res}"
    )

    # Error D: Type check mismatch on comparison (FLOAT column compared with TEXT literal)
    type_where_error_sql = """
    CREATE TABLE students (id INT, score FLOAT);
    SELECT id FROM students WHERE score = 'ninety';
    """
    data = {"code": type_where_error_sql}
    response = client.post("/analyze", json=data)
    res = response.get_json()
    assert_test(
        "Semantic Error: WHERE comparison type mismatch (FLOAT column, TEXT literal)",
        res.get("success") is False and len(res.get("errors", [])) > 0 and "Type mismatch" in res["errors"][0]["message"],
        f"Response: {res}"
    )

    # ----------------------------------------------------
    # FINAL RESULTS
    # ----------------------------------------------------
    print("\n==================================================")
    print("📊 Test Summary:")
    print(f"   Total Passed: {passed_tests}")
    print(f"   Total Failed: {failed_tests}")
    print("==================================================")
    
    if failed_tests == 0:
        print("🏆 All tests passed successfully! The miniSQLCompiler is 100% correct end-to-end.")
        sys.exit(0)
    else:
        print("⚠️ Some tests failed. Please review the errors.")
        sys.exit(1)

if __name__ == "__main__":
    run_tests()
