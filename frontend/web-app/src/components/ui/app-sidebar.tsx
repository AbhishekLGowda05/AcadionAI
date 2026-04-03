"use client"

import * as React from "react"
import {
  Building2,
  Calendar,
  ChevronDown,
  DollarSign,
  GraduationCap,
  LayoutDashboard,
  LayoutGrid,
  Megaphone,
  MessageSquare,
  Package,
  Search,
  Settings,
  UserCheck,
  UserCircle,
  Users,
  BriefcaseBusiness,
  BarChart3,
  BookOpen,
  ClipboardList,
  FileText,
  LineChart,
  CalendarCheck,
  Award,
  CalendarDays,
  CheckSquare,
  Image,
  CreditCard,
  Receipt,
  Tag,
  RotateCcw,
  Wallet,
  Puzzle,
  LayoutTemplate,
  Layers,
  UserCog,
  Percent,
} from "lucide-react"

import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSub,
  SidebarMenuSubButton,
  SidebarMenuSubItem,
} from "@/components/ui/sidebar"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"

export function AppSidebar(props: React.ComponentProps<typeof Sidebar>) {


  const academics = [
    { name: "Subjects", icon: "BookOpen", href: "/subjects" },
    { name: "Classes", icon: "Users", href: "/classes" },
    { name: "Teachers", icon: "UserCheck", href: "/teachers" },
    { name: "Exams", icon: "ClipboardList", href: "/exams" },
    { name: "Grades", icon: "FileText", href: "/grades" },
    { name: "CO Attainment", icon: "BarChart3", href: "/co-attainment" },
    { name: "Results", icon: "LineChart", href: "/results" },
    { name: "Analytics", icon: "BarChart3", href: "/analytics" },
    { name: "Attendance", icon: "CalendarCheck", href: "/attendance" },
    { name: "Students", icon: "Users", href: "/students" },
    { name: "Clubs & Activities", icon: "Award", href: "/clubs-activities" },
    { name: "Achievements", icon: "Award", href: "/achievements" },
    { name: "Leave Management", icon: "CalendarDays", href: "/leave-management" },
    { name: "Task Manager", icon: "CheckSquare", href: "/task-manager" },
  ];

  const hr = [
    { name: "Dashboard", icon: LayoutGrid, href: "/" },
    { name: "Staff Management", icon: Users, href: "/staff-management" },
    { name: "Departments", icon: Building2, href: "/departments" },
    { name: "Staff Wall", icon: MessageSquare, href: "/staff-wall" },
    { name: "Staff Attendance", icon: CalendarCheck, href: "/staff-attendance" },
  ];

  const finance = [
    { name: "Invoices", icon: FileText, href: "/invoices" },
    { name: "Payments", icon: CreditCard, href: "/payments" },
    { name: "Vouchers", icon: Receipt, href: "/vouchers" },
    { name: "Discount", icon: Tag, href: "/discount" },
    { name: "Refund", icon: RotateCcw, href: "/refund" },
    { name: "Budget", icon: Wallet, href: "/budget" },
    { name: "Fee Components", icon: Puzzle, href: "/fee-components" },
    { name: "Fee Templates", icon: LayoutTemplate, href: "/fee-templates" },
    { name: "Class Assignments", icon: Layers, href: "/class-assignments" },
    { name: "Student Overrides", icon: UserCog, href: "/student-overrides" },
    { name: "Student Discounts", icon: Percent, href: "/student-discounts" },
  ];

  const media = [
    { name: "Albums", icon: Image, href: "/albums" },
    { name: "Products", icon: Package, href: "/products" },
  ];

  const iconMap = {
    GraduationCap,
    BarChart3,
    BookOpen,
    Users,
    ClipboardList,
    FileText,
    LineChart,
    CalendarCheck,
    UserCheck,
    Award,
    CalendarDays,
    CheckSquare,
  };


  return (
    <Sidebar {...props}>
      <SidebarHeader>
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <input
            type="search"
            placeholder="Search modules..."
            className="flex h-9 w-full rounded-md border border-input bg-muted/50 px-3 py-1 text-sm shadow-sm transition-colors file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50 pl-8"
          />
        </div>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarMenu>

            {/* Dashboard (Active) */}
            <SidebarMenuItem>
              <SidebarMenuButton className="w-full">
                <SidebarMenuSubButton className="w-full" href="/">
                  <LayoutDashboard className="text-muted-foreground" />
                  <span className="font-medium">Dashboard</span>
                </SidebarMenuSubButton>
              </SidebarMenuButton>
              {/* AI Timetable Generator as an item directly under */}
              <div className="mt-1">
                <SidebarMenuButton className="bg-muted hover:bg-muted/80 h-12">
                  <SidebarMenuSubButton href="/ai-timetable-generator">
                    <Settings className="h-4 w-4 shrink-0 text-muted-foreground" />
                    <span className="text-sm font-medium whitespace-normal leading-tight">AI Timetable Generator</span>
                  </SidebarMenuSubButton>
                </SidebarMenuButton>
              </div>
            </SidebarMenuItem>

            {/* Academics */}
            <Collapsible defaultOpen className="group/collapsible mt-1">
              <SidebarMenuItem>
                <CollapsibleTrigger asChild>
                  <SidebarMenuButton>
                    <GraduationCap className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
                    <span className="font-medium">Academics</span>
                    <ChevronDown className="ml-auto h-4 w-4 transition-transform group-data-[state=open]/collapsible:rotate-180" />
                  </SidebarMenuButton>
                </CollapsibleTrigger>
                <CollapsibleContent>
                  <SidebarMenuSub>
                    {
                      academics.map((item, index) => {
                        const Icon = iconMap[item.icon as keyof typeof iconMap];
                        return (
                          <SidebarMenuSubItem key={index}>
                            <SidebarMenuSubButton href={"/academics" + item.href}>
                              {Icon && <Icon className="mr-2 h-4 w-4" />}
                              <span className="font-medium">{item.name}</span>
                            </SidebarMenuSubButton>
                          </SidebarMenuSubItem>
                        )
                      })
                    }
                  </SidebarMenuSub>
                </CollapsibleContent>
              </SidebarMenuItem>
            </Collapsible>

            {/* HR Module */}
            <Collapsible className="group/collapsible">
              <SidebarMenuItem>
                <CollapsibleTrigger asChild>
                  <SidebarMenuButton>
                    <BriefcaseBusiness className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
                    <span className="font-medium">HR Module</span>
                    <ChevronDown className="ml-auto h-4 w-4 transition-transform group-data-[state=open]/collapsible:rotate-180" />
                  </SidebarMenuButton>
                </CollapsibleTrigger>
                <CollapsibleContent>
                  <SidebarMenuSub>
                    {
                      hr.map((item, index) => {
                        const Icon = item.icon;

                        return (
                          <SidebarMenuSubItem key={index}>
                            <SidebarMenuSubButton href={"/hr" + item.href}>
                              <Icon className="mr-2 h-4 w-4" />
                              <span className="font-medium">{item.name}</span>
                            </SidebarMenuSubButton>
                          </SidebarMenuSubItem>
                        )
                      })
                    }
                  </SidebarMenuSub>
                </CollapsibleContent>
              </SidebarMenuItem>
            </Collapsible>

            {/* Announcements */}
            <SidebarMenuItem>
              <SidebarMenuButton>
                <Megaphone className="text-muted-foreground" />
                <span className="font-medium">Announcements</span>
              </SidebarMenuButton>
            </SidebarMenuItem>

            {/* Messages */}
            <SidebarMenuItem>
              <SidebarMenuButton>
                <MessageSquare className="text-muted-foreground" />
                <span className="font-medium">Messages</span>
              </SidebarMenuButton>
            </SidebarMenuItem>

            {/* Finance */}
            <Collapsible className="group/collapsible">
              <SidebarMenuItem>
                <CollapsibleTrigger asChild>
                  <SidebarMenuButton>
                    <DollarSign className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
                    <span className="font-medium">Finance</span>
                    <ChevronDown className="ml-auto h-4 w-4 transition-transform group-data-[state=open]/collapsible:rotate-180" />
                  </SidebarMenuButton>
                </CollapsibleTrigger>
                <CollapsibleContent>
                  <SidebarMenuSub>
                    {
                      finance.map((item, index) => {
                        const Icon = item.icon;

                        return (
                          <SidebarMenuSubItem key={index}>
                            <SidebarMenuSubButton href={"/finance" + item.href}>
                              <Icon className="mr-2 h-4 w-4" />
                              <span className="font-medium">{item.name}</span>
                            </SidebarMenuSubButton>
                          </SidebarMenuSubItem>
                        )
                      })
                    }
                  </SidebarMenuSub>
                </CollapsibleContent>
              </SidebarMenuItem>
            </Collapsible>

            {/* Events */}
            <SidebarMenuItem>
              <SidebarMenuButton>
                <Calendar className="text-muted-foreground" />
                <span className="font-medium">Events</span>
              </SidebarMenuButton>
            </SidebarMenuItem>

            {/* Media & Store */}
            <Collapsible className="group/collapsible">
              <SidebarMenuItem>
                <CollapsibleTrigger asChild>
                  <SidebarMenuButton>
                    <Package className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
                    <span className="font-medium">Media & Store</span>
                    <ChevronDown className="ml-auto h-4 w-4 transition-transform group-data-[state=open]/collapsible:rotate-180" />
                  </SidebarMenuButton>
                </CollapsibleTrigger>
                <CollapsibleContent>
                  <SidebarMenuSub>
                    {/* Add sub items here later if needed */}
                    {
                      media.map((item, index) => {
                        const Icon = item.icon;

                        return (
                          <SidebarMenuSubItem key={index}>
                            <SidebarMenuSubButton href={"/media" + item.href}>
                              <Icon className="mr-2 h-4 w-4" />
                              <span className="font-medium">{item.name}</span>
                            </SidebarMenuSubButton>
                          </SidebarMenuSubItem>
                        )
                      })
                    }
                  </SidebarMenuSub>
                </CollapsibleContent>
              </SidebarMenuItem>
            </Collapsible>

          </SidebarMenu>
        </SidebarGroup>
      </SidebarContent>
    </Sidebar>
  )
}