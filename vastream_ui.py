# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'vastream.ui'
##
## Created by: Qt User Interface Compiler version 6.8.2
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QPushButton, QSizePolicy, QTextEdit, QVBoxLayout,
    QWidget)

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(1050, 650)
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.mainLayout = QHBoxLayout(self.centralwidget)
        self.mainLayout.setObjectName(u"mainLayout")
        self.leftLayout = QVBoxLayout()
        self.leftLayout.setObjectName(u"leftLayout")
        self.lbl_image = QLabel(self.centralwidget)
        self.lbl_image.setObjectName(u"lbl_image")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.lbl_image.sizePolicy().hasHeightForWidth())
        self.lbl_image.setSizePolicy(sizePolicy)
        self.lbl_image.setMinimumSize(QSize(640, 420))
        self.lbl_image.setStyleSheet(u"background-color: #111; color: #aaa;")
        self.lbl_image.setFrameShape(QFrame.Box)
        self.lbl_image.setAlignment(Qt.AlignCenter)

        self.leftLayout.addWidget(self.lbl_image)

        self.effectsGroup = QGroupBox(self.centralwidget)
        self.effectsGroup.setObjectName(u"effectsGroup")
        self.effectsGroup.setStyleSheet(u"QPushButton { padding: 6px; font-weight: bold; }\n"
"QPushButton:checked { background-color: #2e7d32; color: white; }")
        self.effectsGrid = QGridLayout(self.effectsGroup)
        self.effectsGrid.setObjectName(u"effectsGrid")
        self.btnGlasses = QPushButton(self.effectsGroup)
        self.btnGlasses.setObjectName(u"btnGlasses")
        self.btnGlasses.setCheckable(True)

        self.effectsGrid.addWidget(self.btnGlasses, 0, 0, 1, 1)

        self.btnMustach = QPushButton(self.effectsGroup)
        self.btnMustach.setObjectName(u"btnMustach")
        self.btnMustach.setCheckable(True)

        self.effectsGrid.addWidget(self.btnMustach, 0, 1, 1, 1)

        self.btnBeer = QPushButton(self.effectsGroup)
        self.btnBeer.setObjectName(u"btnBeer")
        self.btnBeer.setCheckable(True)

        self.effectsGrid.addWidget(self.btnBeer, 0, 2, 1, 1)

        self.btnPeace = QPushButton(self.effectsGroup)
        self.btnPeace.setObjectName(u"btnPeace")
        self.btnPeace.setCheckable(True)

        self.effectsGrid.addWidget(self.btnPeace, 0, 3, 1, 1)

        self.btnLike = QPushButton(self.effectsGroup)
        self.btnLike.setObjectName(u"btnLike")
        self.btnLike.setCheckable(True)

        self.effectsGrid.addWidget(self.btnLike, 1, 0, 1, 1)

        self.btnWave = QPushButton(self.effectsGroup)
        self.btnWave.setObjectName(u"btnWave")
        self.btnWave.setCheckable(True)

        self.effectsGrid.addWidget(self.btnWave, 1, 1, 1, 1)

        self.btnRock = QPushButton(self.effectsGroup)
        self.btnRock.setObjectName(u"btnRock")
        self.btnRock.setCheckable(True)

        self.effectsGrid.addWidget(self.btnRock, 1, 2, 1, 1)

        self.btnIdea = QPushButton(self.effectsGroup)
        self.btnIdea.setObjectName(u"btnIdea")
        self.btnIdea.setCheckable(True)

        self.effectsGrid.addWidget(self.btnIdea, 1, 3, 1, 1)


        self.leftLayout.addWidget(self.effectsGroup)

        self.leftLayout.setStretch(0, 1)

        self.mainLayout.addLayout(self.leftLayout)

        self.chatGroup = QGroupBox(self.centralwidget)
        self.chatGroup.setObjectName(u"chatGroup")
        self.chatLayout = QVBoxLayout(self.chatGroup)
        self.chatLayout.setObjectName(u"chatLayout")
        self.lblViewers = QLabel(self.chatGroup)
        self.lblViewers.setObjectName(u"lblViewers")
        self.lblViewers.setStyleSheet(u"font-weight: bold; color: #1976d2;")

        self.chatLayout.addWidget(self.lblViewers)

        self.txtChat = QTextEdit(self.chatGroup)
        self.txtChat.setObjectName(u"txtChat")
        self.txtChat.setReadOnly(True)

        self.chatLayout.addWidget(self.txtChat)

        self.inputUser = QLineEdit(self.chatGroup)
        self.inputUser.setObjectName(u"inputUser")

        self.chatLayout.addWidget(self.inputUser)

        self.msgRow = QHBoxLayout()
        self.msgRow.setObjectName(u"msgRow")
        self.inputMsg = QLineEdit(self.chatGroup)
        self.inputMsg.setObjectName(u"inputMsg")

        self.msgRow.addWidget(self.inputMsg)

        self.btnSend = QPushButton(self.chatGroup)
        self.btnSend.setObjectName(u"btnSend")

        self.msgRow.addWidget(self.btnSend)


        self.chatLayout.addLayout(self.msgRow)


        self.mainLayout.addWidget(self.chatGroup)

        self.mainLayout.setStretch(0, 3)
        self.mainLayout.setStretch(1, 1)
        MainWindow.setCentralWidget(self.centralwidget)

        self.retranslateUi(MainWindow)

        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"Video y Audio Stream", None))
        self.lbl_image.setText(QCoreApplication.translate("MainWindow", u"Esperando se\u00f1al de video...", None))
        self.effectsGroup.setTitle(QCoreApplication.translate("MainWindow", u"Efectos y Gestos de Streaming", None))
        self.btnGlasses.setText(QCoreApplication.translate("MainWindow", u"Lentes", None))
        self.btnMustach.setText(QCoreApplication.translate("MainWindow", u"Bigote", None))
        self.btnBeer.setText(QCoreApplication.translate("MainWindow", u"Gesto: Beber (Cerveza)", None))
        self.btnPeace.setText(QCoreApplication.translate("MainWindow", u"Gesto: Paz", None))
        self.btnLike.setText(QCoreApplication.translate("MainWindow", u"Gesto: Pulgar Arriba", None))
        self.btnWave.setText(QCoreApplication.translate("MainWindow", u"Gesto: Saludo (5 dedos)", None))
        self.btnRock.setText(QCoreApplication.translate("MainWindow", u"Gesto: Rock", None))
        self.btnIdea.setText(QCoreApplication.translate("MainWindow", u"Gesto: Idea (1 dedo)", None))
        self.chatGroup.setTitle(QCoreApplication.translate("MainWindow", u"Chat en Vivo", None))
        self.lblViewers.setText(QCoreApplication.translate("MainWindow", u"Espectadores conectados: 0", None))
        self.inputUser.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Tu nombre...", None))
        self.inputMsg.setPlaceholderText(QCoreApplication.translate("MainWindow", u"Escribe un mensaje...", None))
        self.btnSend.setText(QCoreApplication.translate("MainWindow", u"Enviar", None))
    # retranslateUi

