workspace "Dorm Guest Pass" "Guest passes for one student dormitory: request, check in, check out." {

    model {
        resident = person "Resident" "Requests and cancels passes for guests"
        guard = person "Security Guard" "Checks guests in and out, sees who is inside"

        dormGuestPass = softwareSystem "Dorm Guest Pass" "Guest passes and visits of one dormitory" {
            webApp = container "Web App" "Pages for residents and security guards" "HTML, JavaScript" "Browser"
            api = container "API" "Business rules and the REST API" "Python"
            database = container "Database" "Passes, guests, residents, guards, SMS to send" "SQLite" "Database"
        }

        smsService = softwareSystem "SMS Service" "Delivers text messages to guests and residents" "External"

        resident -> webApp "Requests and cancels guest passes with"
        guard -> webApp "Checks guests in and out with"
        webApp -> api "Calls" "JSON/HTTP"
        api -> database "Reads and writes" "SQL"
        api -> smsService "Sends pass codes and reminders through" "JSON/HTTPS"
    }

    views {
        systemContext dormGuestPass "context" {
            include *
            autolayout tb
        }

        container dormGuestPass "containers" {
            include *
            autolayout tb
        }

        styles {
            element "Element" {
                color #ffffff
            }
            element "Person" {
                shape Person
                background #08427b
            }
            element "Software System" {
                background #1168bd
            }
            element "Container" {
                background #2f7fc1
            }
            element "Browser" {
                shape WebBrowser
            }
            element "Database" {
                shape Cylinder
            }
            element "External" {
                background #6b6b6b
            }
        }
    }
}
