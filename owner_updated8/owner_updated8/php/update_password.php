<?php
// السماح للطلبات من Firebase Hosting
header("Access-Control-Allow-Origin: https://owner-edac5.web.app");
header("Access-Control-Allow-Methods: POST, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type");

// التعامل مع طلب OPTIONS (preflight)
if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit();
}

// إعدادات الاتصال بقاعدة البيانات
$host = "localhost";
$db_name = "owner";
$username = "root";
$password = "";

try {
    $conn = new PDO("mysql:host=$host;dbname=$db_name", $username, $password);
    
    // استقبال البيانات من JavaScript
    $data = json_decode(file_get_contents("php://input"));
    $email = $data->email;
    $newPass = $data->newPassword;

    // تشفير الباسورد الجديد ليتوافق مع نظام الـ Hash الموجود بجدولك
    $hashedPass = password_hash($newPass, PASSWORD_BCRYPT);

    // تحديث الجدول
    $sql = "UPDATE owner SET password = ? WHERE email = ?";
    $stmt = $conn->prepare($sql);
    $stmt->execute([$hashedPass, $email]);

    echo json_encode(["status" => "success"]);
} catch(PDOException $e) {
    echo json_encode(["status" => "error", "message" => $e->getMessage()]);
}
?>